"""Reproduce a one-component-at-a-time Homework 4 ablation.

Offline mode is the default. API mode calls only the provided fixed generator.
Ground truth is read by the evaluator after retrieval, never by the retriever.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import platform
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from bs4 import BeautifulSoup
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

import hw4


@dataclass(frozen=True)
class Configuration:
    tables: bool = False
    structural_chunks: bool = False
    headers: bool = False
    query_parsing: bool = False
    lexical_normalization: bool = False
    query_reduction: bool = False
    body_index: bool = False
    entity_type_filter: bool = False
    year_filter: bool = False
    per_company: bool = False
    field_ranking: bool = False
    abstention: bool = False


CHANGES = (
    ("tables", "Convert tables with table_to_text"),
    ("structural_chunks", "Use paragraph and table-row boundaries"),
    ("headers", "Add contextual metadata and section headers"),
    ("query_parsing", "Expose structured query fields"),
    ("lexical_normalization", "Normalize word forms in passages and questions"),
    ("query_reduction", "Remove stop words and parsed company/source names from the query"),
    ("body_index", "Index passage bodies without contextual headers"),
    ("entity_type_filter", "Filter company and document type"),
    ("year_filter", "Check document years and explicit data-year coverage"),
    ("per_company", "Reserve one evidence slot per company"),
    ("field_ranking", "Boost precise row labels and matching report years"),
    ("abstention", "Require metric coverage and evidence for every company"),
)


def configurations():
    current = Configuration()
    variants = [("B0", "Naive RAG", current)]
    for number, (field, description) in enumerate(CHANGES, 1):
        following = replace(current, **{field: True})
        changed = [key for key in asdict(current) if getattr(current, key) != getattr(following, key)]
        assert changed == [field]
        variants.append((f"V{number}", description, following))
        current = following
    return variants


def make_chunks(corpus, config):
    chunks = []
    splitter = RecursiveCharacterTextSplitter(chunk_size=hw4.MAX_CHUNK_CHARS, chunk_overlap=200)
    for file_name, html in corpus.items():
        if config.structural_chunks:
            document_chunks = hw4.chunk_document(file_name, html)
            if not config.headers:
                document_chunks = [
                    Document(page_content=c.page_content.split("\n", 1)[1], metadata=dict(c.metadata))
                    for c in document_chunks
                ]
            chunks.extend(document_chunks)
            continue
        soup = BeautifulSoup(html, "html.parser")
        metadata = hw4._document_metadata(file_name, soup)
        if config.tables:
            for table in soup.find_all("table"):
                table.replace_with("\n" + hw4.table_to_text(str(table)) + "\n")
        # B0 deliberately uses get_text() with its defaults, and the same splitter
        # settings are retained in V1. Metadata comes from the document itself.
        text = soup.get_text()
        chunks.extend(
            Document(page_content=part, metadata=dict(metadata))
            for part in splitter.split_text(text)
        )
    return chunks


def make_index(chunks, config):
    if config.body_index:
        return hw4.build_index(chunks)
    tokenize = hw4._tokens if config.lexical_normalization else lambda text: text.lower().split()
    words = [tokenize(chunk.page_content) or [""] for chunk in chunks]
    groups = {}
    for position, chunk in enumerate(chunks):
        key = (hw4.company_key(chunk.metadata["company"]), chunk.metadata["doc_type"])
        groups.setdefault(key, []).append(position)
    return {
        "chunks": chunks, "groups": groups,
        "token_sets": [set(tokens) for tokens in words],
        "bm25": BM25Okapi(words) if words else None,
    }


def select_chunks(index, question, parsed, config):
    if index["bm25"] is None:
        return []
    if config.query_reduction:
        terms = hw4._query_terms(question, parsed)
    elif config.lexical_normalization:
        terms = hw4._tokens(question)
    else:
        terms = question.lower().split()
    if config.abstention and (
        not terms or not parsed["companies"] or len(parsed["companies"]) > hw4.MAX_RETRIEVED
    ):
        return []
    scores = index["bm25"].get_scores(sorted(terms))
    positions = range(len(index["chunks"]))
    if config.entity_type_filter:
        positions = sorted({
            position for name in parsed["companies"]
            for position in index["groups"].get((hw4.company_key(name), parsed["doc_type"]), [])
        })
    ranked = []
    for position in positions:
        chunk = index["chunks"][position]
        if config.year_filter and not hw4._year_is_covered(chunk, parsed["fiscal_year"]):
            continue
        coverage = len(set(terms) & index["token_sets"][position]) / max(1, len(set(terms)))
        if config.abstention and coverage < 0.7:
            continue
        score = float(scores[position])
        if config.field_ranking:
            score += 8 * coverage
            if chunk.metadata.get("is_table"):
                label = chunk.page_content.rsplit("\n", 1)[-1].split("|", 1)[0]
                row_terms = set(hw4._tokens(label)) - hw4._QUERY_STOP_WORDS
                score += 2 + 8 * len(set(terms) & row_terms) / max(1, len(row_terms))
            if chunk.metadata["fiscal_year"] == parsed["fiscal_year"]:
                score += 0.5
        ranked.append((score, position))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    if not config.per_company:
        return [index["chunks"][position] for _, position in ranked[:hw4.MAX_RETRIEVED]]
    selected = []
    if config.per_company:
        for company in parsed["companies"]:
            if len(selected) >= hw4.MAX_RETRIEVED:
                break
            matching = [
                item for item in ranked
                if hw4.company_key(index["chunks"][item[1]].metadata["company"])
                == hw4.company_key(company)
            ]
            if matching:
                selected.append(matching[0])
            elif config.abstention:
                return []
    seen = {
        (index["chunks"][position].metadata["source"], index["chunks"][position].page_content)
        for _, position in selected
    }
    for item in ranked:
        if len(selected) >= hw4.MAX_RETRIEVED:
            break
        chunk = index["chunks"][item[1]]
        identity = (chunk.metadata["source"], chunk.page_content)
        if identity not in seen:
            selected.append(item)
            seen.add(identity)
    selected.sort(key=lambda item: (-item[0], item[1]))
    return [index["chunks"][position] for _, position in selected]


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_rows(path, rows):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def digest_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def forbidden(*args, **kwargs):
    raise RuntimeError("Model invocation is disabled in offline mode")


def usage_snapshot():
    return {
        key: getattr(hw4.USAGE, key) + getattr(hw4.GENERATOR_USAGE, key)
        for key in ("llm_calls", "llm_input_tokens", "llm_output_tokens")
    }


def run_variant(name, description, config, corpus, questions, gold, docs_meta, tables, args):
    destination = args.output_dir / name
    destination.mkdir(parents=True, exist_ok=True)
    before_usage = usage_snapshot()
    started = time.perf_counter()
    chunks = make_chunks(corpus, config)
    parsed = {
        qid: hw4.parse_query(question) if config.query_parsing else {}
        for qid, question in questions.items()
    }
    index = make_index(chunks, config)
    index_seconds = time.perf_counter() - started
    retrieved = {
        qid: select_chunks(index, question, parsed[qid], config)
        for qid, question in questions.items()
    }
    if config == configurations()[-1][2]:
        for qid, question in questions.items():
            assert [id(c) for c in retrieved[qid]] == [
                id(c) for c in hw4.retrieve(index, question)
            ], qid
    retrieval_seconds = time.perf_counter() - started - index_seconds
    identities = {id(chunk) for chunk in chunks}
    assert all(
        len(found) <= hw4.MAX_RETRIEVED and all(id(c) in identities for c in found)
        for found in retrieved.values()
    )
    if name == "B0" and chunks:
        assert all(found for found in retrieved.values())
    answers = {qid: "NOT_FOUND" if not found else "" for qid, found in retrieved.items()}
    failures = []
    if args.mode == "api":
        def answer(item):
            qid, question = item
            try:
                return qid, hw4.generate(question, retrieved[qid]), None
            except Exception as error:
                return qid, "", type(error).__name__
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for qid, answer_text, error in pool.map(answer, questions.items()):
                answers[qid] = answer_text
                if error:
                    failures.append({"id": qid, "error_type": error})
    rows = []
    contexts = []
    for qid, question in questions.items():
        found = retrieved[qid]
        expected = gold[qid]
        answer_known = args.mode == "api" or not found
        correct = hw4.answer_correct(answers[qid], expected) if answer_known else ""
        rows.append({
            "id": qid, "category": expected["category"], "question": question,
            "parsed": json.dumps(parsed[qid]), "parse_score": hw4.parse_score(parsed[qid], expected),
            "retrieved": ";".join(sorted({c.metadata["source"] for c in found})),
            "valid": True, "retrieval_hit": hw4.retrieval_hit(found, expected) if expected["evidence"] else "",
            "answer": answers[qid], "correct": correct,
            "expected": expected["answer"] if correct is False else "",
            "mode": args.mode,
            "context_sha256": hashlib.sha256(hw4.format_context(found).encode("utf-8")).hexdigest(),
        })
        contexts.append({
            "id": qid,
            "chunks": [{"metadata": c.metadata, "page_content": c.page_content} for c in found],
        })
    answerable = [row for row in rows if gold[row["id"]]["evidence"]]
    unanswerable = [row for row in rows if not gold[row["id"]]["evidence"]]
    category_recall = {
        category: sum(row["retrieval_hit"] for row in answerable if row["category"] == category) /
        max(1, sum(row["category"] == category for row in answerable))
        for category in sorted({row["category"] for row in answerable})
    }
    by_file = {
        file_name: [c for c in chunks if c.metadata["source"] == file_name]
        for file_name in corpus
    }
    document_checks = {
        file_name: hw4.document_problems(by_file[file_name], None, meta, file_name)
        for file_name, meta in docs_meta.items()
    }
    table_scores = []
    if config.tables:
        table_scores = [
            hw4.table_score(hw4.table_to_text(table["html"]), table) for table in tables
        ]
    delta_usage = {key: value - before_usage[key] for key, value in usage_snapshot().items()}
    if args.mode == "offline":
        assert not any(delta_usage.values())
    total_seconds = time.perf_counter() - started
    metrics = {
        "variant": name, "change": description, "configuration": asdict(config), "mode": args.mode,
        "questions": len(rows), "chunks": len(chunks), "max_chunk_chars": max(len(c.page_content) for c in chunks),
        "table_conversion_score": sum(table_scores) / len(table_scores) if table_scores else None,
        "document_pass_rate": sum(not problems for problems in document_checks.values()) / len(document_checks),
        "query_parse_score": sum(row["parse_score"] for row in rows) / len(rows),
        "valid_nonempty_rate": sum(bool(row["retrieved"]) for row in answerable) / len(answerable),
        "recall_at_5": sum(row["retrieval_hit"] for row in answerable) / len(answerable),
        "answerable_kept": sum(bool(row["retrieved"]) for row in answerable) / len(answerable),
        "unanswerable_rejected": sum(not row["retrieved"] for row in unanswerable) / len(unanswerable),
        "answer_accuracy": sum(row["correct"] is True for row in rows) / len(rows) if args.mode == "api" else None,
        "category_recall": category_recall,
        "index_seconds": index_seconds, "retrieval_seconds": retrieval_seconds, "total_seconds": total_seconds,
        "within_time_limit": total_seconds <= hw4.TIME_LIMIT_SECONDS,
        "usage": delta_usage,
        "cost_usd": (delta_usage["llm_input_tokens"] * hw4.PRICE_LLM_INPUT + delta_usage["llm_output_tokens"] * hw4.PRICE_LLM_OUTPUT) / 1e6,
        "api_complete": args.mode == "api" and not failures,
        "generator_failures": failures,
        "retrieval_misses": [row["id"] for row in answerable if not row["retrieval_hit"]],
        "false_rejections": [row["id"] for row in answerable if not row["retrieved"]],
        "false_acceptances": [row["id"] for row in unanswerable if row["retrieved"]],
        "document_failures": {file_name: problems for file_name, problems in document_checks.items() if problems},
        "table_score_scope": "Standalone converter check, not the flattened B0/V1 passage representation",
    }
    write_rows(destination / "results.csv", rows)
    write_json(destination / "metrics.json", metrics)
    temporary = destination / "contexts.jsonl.tmp"
    temporary.write_text(
        "".join(json.dumps(context, ensure_ascii=False) + "\n" for context in contexts),
        encoding="utf-8",
    )
    temporary.replace(destination / "contexts.jsonl")
    print(
        f"{name:>3} recall={metrics['recall_at_5']:.3f} "
        f"kept={metrics['answerable_kept']:.3f} "
        f"rejected={metrics['unanswerable_rejected']:.3f} time={total_seconds:.3f}s"
    )
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-folder", type=Path, default=Path("public_test"))
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--mode", choices=("offline", "api"), default="offline")
    parser.add_argument("--variants", nargs="+")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--update-readme", action="store_true", help="replace only the marked measured-results table")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    if args.update_readme and args.variants:
        parser.error("--update-readme requires a complete run without --variants")
    args.output_dir = args.output_dir or Path("experiments") / args.mode
    args.output_dir.mkdir(parents=True, exist_ok=True)
    variants = configurations()
    if args.variants:
        unknown = set(args.variants) - {name for name, _, _ in variants}
        if unknown:
            parser.error(f"Unknown variants {sorted(unknown)}")
        variants = [item for item in variants if item[0] in args.variants]
    if args.mode == "offline":
        hw4.make_llm = forbidden
        hw4._chat = forbidden
        hw4.generate = forbidden
    elif not os.getenv("DEEPSEEK_API_KEY"):
        parser.error("DEEPSEEK_API_KEY is required in API mode")
    corpus = hw4.load_corpus(args.data_folder / "corpus")
    questions = hw4.load_json(args.data_folder / "questions.json")
    gold = hw4.load_json(args.data_folder / "ground_truth.json")
    docs_meta = hw4.load_json(args.data_folder / "docs.json")
    tables = hw4.load_json(args.data_folder / "tables.json")
    if not corpus or not questions or not gold or not docs_meta or not tables:
        parser.error("A complete evaluation dataset is required")
    inputs = {
        str(path.relative_to(args.data_folder)).replace("\\", "/"): digest_file(path)
        for path in sorted(args.data_folder.rglob("*")) if path.is_file()
    }
    manifest = {
        "mode": args.mode, "hw4_sha256": digest_file(Path(hw4.__file__)),
        "script_sha256": digest_file(Path(__file__)), "input_sha256": inputs,
        "python": platform.python_version(), "platform": platform.platform(),
        "dependencies": {package: importlib.metadata.version(package) for package in (
            "beautifulsoup4", "rank-bm25", "langchain-core", "langchain-text-splitters", "langchain-deepseek", "python-dotenv"
        )},
        "variants": [name for name, _, _ in variants],
        "model": hw4.LLM_MODEL,
        "generator_prompt_sha256": hashlib.sha256(hw4.GENERATOR_PROMPT.encode("utf-8")).hexdigest(),
        "splitter": {"chunk_size": hw4.MAX_CHUNK_CHARS, "chunk_overlap": 200, "separators": "RecursiveCharacterTextSplitter defaults"},
    }
    write_json(args.output_dir / "manifest.json", manifest)
    summaries = [
        run_variant(name, description, config, corpus, questions, gold, docs_meta, tables, args)
        for name, description, config in variants
    ]
    write_json(args.output_dir / "summary.json", summaries)
    keys = ("variant", "change", "chunks", "query_parse_score", "recall_at_5", "answerable_kept", "unanswerable_rejected", "answer_accuracy", "index_seconds", "retrieval_seconds", "total_seconds", "cost_usd", "api_complete")
    write_rows(args.output_dir / "summary.csv", [{key: summary[key] for key in keys} for summary in summaries])
    lines = [
        "| Version | Only change from preceding version | Parse | Recall@5 | Kept | Rejected | Answer accuracy | Build (s) | Total (s) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for summary in summaries:
        accuracy = f"{summary['answer_accuracy']:.1%}" if summary["answer_accuracy"] is not None else "Pending API run"
        lines.append(
            f"| {summary['variant']} | {summary['change']} | {summary['query_parse_score']:.1%} | "
            f"{summary['recall_at_5']:.1%} | {summary['answerable_kept']:.1%} | "
            f"{summary['unanswerable_rejected']:.1%} | {accuracy} | "
            f"{summary['index_seconds']:.3f} | {summary['total_seconds']:.3f} |"
        )
    table_markdown = "\n".join(lines) + "\n"
    (args.output_dir / "summary.md").write_text(table_markdown, encoding="utf-8")
    if args.update_readme:
        readme = Path(__file__).parent / "README.md"
        start, end = "<!-- ABLATION_TABLE_START -->", "<!-- ABLATION_TABLE_END -->"
        text = readme.read_text(encoding="utf-8")
        assert text.count(start) == text.count(end) == 1, "README table markers are missing"
        beginning, remaining = text.split(start)
        _, ending = remaining.split(end)
        temporary = readme.with_suffix(".md.tmp")
        temporary.write_text(
            beginning + start + "\n" + table_markdown + end + ending, encoding="utf-8"
        )
        temporary.replace(readme)
    if any(not summary["within_time_limit"] or summary["generator_failures"] for summary in summaries):
        raise SystemExit("An experiment exceeded the time limit or had generator failures. Inspect metrics.json.")


if __name__ == "__main__":
    main()
