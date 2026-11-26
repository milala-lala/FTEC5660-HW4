# FTEC5660-HW4

Student name [请填写姓名]  
Student ID [请填写学号]  
Public submission repository [请填写自己的公开 GitHub 仓库链接]

## Homework 4 solution

### Evidence available in this submission

The supplied `results.csv` contains **60 correct answers out of 60**. Its answers were independently re-scored against `public_test/ground_truth.json`, including the accepted aliases and rejected comparison options. The saved observation and CSV checksum are in [provided_run_summary.json](experiments/provided_run_summary.json). The provided file covers 22 table questions, 12 comparisons, 12 factual questions and 14 unanswerable questions, with every category correct. This is a public-set observation. The private-set grade and the 25 manually assessed points depend on the teaching team's evaluation.

The experiments delivered here cover the retrieval pipeline for every version from B0 through V12. Their API answer-accuracy cells are pending a user-run generator evaluation. The original CSV has no runtime, token counters, costs or exact passage hashes, so those quantities for that earlier run remain unavailable. The final offline run matches the supplied CSV's question, parsed fields, source names, validity and retrieval-hit fields. Its passage hashes also match the isolated-copy reproduction. Those two comparisons are recorded in [verification.json](experiments/clean_offline/verification.json).

### Pipeline

```mermaid
flowchart TD
    A[Input HTML documents] --> B[Read company, review fiscal year and document type]
    A --> C[Convert tables to labelled rows with original values and units]
    B --> D[Build paragraph and table-row chunks with short context headers]
    C --> D
    D --> E[Build BM25 from passage bodies and retain original Documents]
    Q[Question] --> P[Parse all subject companies, requested data year and document type]
    P --> F[Filter company and document type]
    E --> F
    F --> G[Check data-year coverage, including comparative and forecast columns]
    G --> H[Retrieve evidence for each requested company]
    H --> I[Rank using BM25, metric coverage and precise row labels]
    I --> J{Evidence covers every company and the requested metric?}
    J -->|Yes| K[Deduplicate and return at most five original chunks]
    J -->|No| L[Return an empty list]
    K --> M[Provided fixed generator]
    L --> N[NOT_FOUND]
```

The implementation starts with the document's opening text, taking a research report's company from its subject heading and taking its fiscal year from the year being reviewed. Each table row keeps its caption, original numeric spelling and explicit column labels. Paragraphs and table rows become small passages with their section context, while long prose is split with overlap. BM25 scores normalized passage bodies, and a separate metadata lookup selects the requested company and document type. The requested data year can match a report year, an explicit comparative column or a forecast reference. For a comparison, retrieval reserves a passage for each company before filling the remaining slots. Row-label precision helps distinguish cash held at year end from changes in cash. A candidate also needs at least 70% coverage of the informative query terms, and every requested company needs evidence. The output consists of the original indexed `Document` objects, with a maximum of five. All five functions are deterministic and use lexical methods. Company identities and indexes are derived from the current inputs.

### Experimental protocol

Every experiment reads the same 40 HTML files and 60 questions. B0 follows the handout directly. It uses `BeautifulSoup(html, "html.parser").get_text()`, `RecursiveCharacterTextSplitter` with a 1,500-character limit and 200-character overlap, metadata extracted from each document, and `BM25Okapi` with `text.lower().split()` for both passages and questions. It retrieves top five over the entire corpus. B0 performs no query parsing and returns passages for every question when the corpus is nonempty.

Each following row switches exactly one named component on. The frozen configuration and an assertion in `configurations()` enforce that rule. Table serialization and structural passage construction are separate stages. Contextual headers are added in their own stage. Word-form normalization is separate from reducing the question to informative terms. Company/type filtering, year coverage, per-company evidence allocation, field-aware ranking and abstention also have separate switches. The early structured-passage stage retains the final chunker's boundaries and strips its textual prefix, so adding the prefix in V3 leaves the passage boundaries fixed.

The query-parsing step in V4 exposes the three fields without filtering the candidates yet. V5 changes tokenization in passages and questions. V6 uses the parsed company fields to remove subject names and source-broker wording from the lexical query, and removes stop words and numeric tokens. V7 changes only the indexed field, keeping the contextual header available to the generator while scoring the body. This ordering makes the interactions visible. The measured differences describe this sequence of additions.

`ground_truth.json`, `docs.json` and `tables.json` are used for scoring after the retrieval decisions. They supply no company list, answers or evidence to the retrieval functions. The manifest saves input hashes, source hashes, package versions and splitter settings. Per-version CSVs save question-level outcomes, and `contexts.jsonl` saves exactly what was retrieved. V12 is checked against `hw4.retrieve` for every question, including object identity and order.

### Measured ablation results

Recall@5 is measured on the 46 answerable questions. Kept is the fraction of those questions receiving passages. Rejected is the fraction of the 14 unanswerable questions receiving an empty list. Parse is the mean of the three field scores over all 60 questions. Versions B0 through V3 expose no parsed fields, which gives a diagnostic parse score of zero. Build time includes document processing, query parsing and index construction. Offline total time additionally includes retrieval and evaluation checks.

<!-- ABLATION_TABLE_START -->
| Version | Only change from preceding version | Parse | Recall@5 | Kept | Rejected | Answer accuracy | Build (s) | Total (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | Naive RAG | 0.0% | 28.3% | 100.0% | 0.0% | Pending API run | 0.559 | 0.682 |
| V1 | Convert tables with table_to_text | 0.0% | 37.0% | 100.0% | 0.0% | Pending API run | 1.123 | 1.351 |
| V2 | Use paragraph and table-row boundaries | 0.0% | 10.9% | 100.0% | 0.0% | Pending API run | 1.251 | 2.514 |
| V3 | Add contextual metadata and section headers | 0.0% | 43.5% | 100.0% | 0.0% | Pending API run | 1.476 | 2.862 |
| V4 | Expose structured query fields | 100.0% | 43.5% | 100.0% | 0.0% | Pending API run | 1.304 | 2.776 |
| V5 | Normalize word forms in passages and questions | 100.0% | 82.6% | 100.0% | 0.0% | Pending API run | 1.416 | 2.857 |
| V6 | Remove stop words and parsed company/source names from the query | 100.0% | 26.1% | 100.0% | 0.0% | Pending API run | 1.382 | 2.019 |
| V7 | Index passage bodies without contextual headers | 100.0% | 19.6% | 100.0% | 0.0% | Pending API run | 1.393 | 1.928 |
| V8 | Filter company and document type | 100.0% | 78.3% | 100.0% | 35.7% | Pending API run | 1.308 | 1.566 |
| V9 | Check document years and explicit data-year coverage | 100.0% | 93.5% | 100.0% | 71.4% | Pending API run | 1.476 | 1.899 |
| V10 | Reserve one evidence slot per company | 100.0% | 93.5% | 100.0% | 71.4% | Pending API run | 1.321 | 1.842 |
| V11 | Boost precise row labels and matching report years | 100.0% | 100.0% | 100.0% | 71.4% | Pending API run | 1.264 | 1.867 |
| V12 | Require metric coverage and evidence for every company | 100.0% | 100.0% | 100.0% | 100.0% | Pending API run | 1.452 | 2.141 |
<!-- ABLATION_TABLE_END -->

The table comes from [summary.csv](experiments/offline/summary.csv), with the complete records in [summary.json](experiments/offline/summary.json). Each version has a `results.csv`, `metrics.json` and `contexts.jsonl` under `experiments/offline/<version>/`. The offline study made zero model calls and incurred zero API charges. Generator tokens, generator cost and end-to-end latency for each ablation remain pending the API experiment. After an API run, these measurements are written to `experiments/api/`, and `--update-readme` replaces the measured-results table using that run's data.

### What changed, and what the results show

**V1 improved recall from 28.3% to 37.0%.** The baseline can concatenate adjacent cells, leaving row names and different years' values in one stream. Serializing each row restores the associations. That improvement alone leaves many questions with passages about the wrong company or year.

The move to small structural passages in **V2 reduced recall to 10.9%**. Most short table rows contain a metric and values but have few company words. Without their context headers and with whitespace tokenization, they compete poorly against passages that repeat the question's year or name. **V3 recovered recall to 43.5%** by attaching the subject, report year, document type and section. It changed the textual header while keeping the V2 boundaries.

**V4 kept recall at 43.5%.** Its parse score reached 100%, yet its candidates and lexical query were still the same as V3. The result separates correct field extraction from actually applying those fields. **V5 then reached 82.6%.** Normalization connects possessives, punctuation, officer titles and word forms such as employees and employee. All 22 table questions and all 12 factual questions became hits at this stage, while comparisons still often lacked one required fact.

There was a sharp drop in **V6, to 26.1%**, when company names and years were removed from the lexical query before their filters were active. A generic query such as revenue could now match every company. **V7 fell further to 19.6%** after removing contextual headers from the indexed text. Their section words had supplied additional ranking cues. These results explain why the final design couples a focused body query with explicit metadata constraints. Neither reduction helps on its own in this ordering.

**V8 raised recall to 78.3%.** Exact company and document-type filtering removed look-alike company matches and rejected all five questions about absent companies. **V9 reached 93.5%**, and rejection rose from 35.7% to 71.4%. It excluded unsupported years while retaining prior-year columns and forecast references. Three cash comparisons remained retrieval misses.

Reserving a slot per company in **V10 left recall at 93.5%**. At this point both companies could be represented, but the passages could still concern the wrong cash-flow row. The remaining misses were q021, q023 and q056. **V11 reached 100%** after the field-aware ranking component preferred precise metric labels and matching report years. Finally, **V12 kept all 46 answerable questions and rejected all 14 unanswerable ones**, increasing rejection from 71.4% to 100%. The extra rejects were the four questions about undisclosed metrics.

V12 is the selected default. It reproduces the current `hw4.py`, obtains full public retrieval coverage and matches the supplied run's recorded retrieval fields. The supplied answers also score 60/60. The fixed 0.7 lexical threshold remains a rule to examine on new wording. These experiments use one small public corpus, and their ordered gains do not establish that each component helps in every possible configuration.

### Concrete error analysis

For **q002**, the correct subject is Brightwater Software. V5 retrieves its revenue passage, while V6's highest-scoring passages are about Brightwater Energy after the company words have been removed from the query. `experiments/offline/V5/contexts.jsonl` and the corresponding V6 file show the actual passages. V8 repairs this by selecting the exact normalized company key before ranking.

**q030** asks for cash held at 31 December 2025. V8 includes high-ranking FY2024 cash-flow passages, which cannot supply that year-end figure. V9 excludes those passages unless their bodies explicitly cover the requested data year, and retrieves the FY2025 evidence. This case also shows why a blanket equality rule between question year and report year would be too restrictive. FY2023 columns in FY2024 reports and FY2026E columns in FY2025 research reviews need to remain eligible.

The remaining comparison failure in **q021** has a different cause. V10 retrieves passages from both Northgate companies, yet cash changes and beginning balances occupy useful slots. V11 ranks the cash-at-end-of-year rows for FY2024, which contain 215.7 for Northgate Robotics and 114.5 for Northgate Payments. Company coverage and metric coverage have separate roles here.

For **q019**, company, year and document-type filters all succeed, but the requested lobbying expense is absent. V11 still returns other expense rows, including research and development. V12 rejects these because they lack the requested informative terms. The other three unsupported-metric questions, q025, q033 and q039, are also rejected. The final supplied API CSV contains no answer errors to classify, so the examples above come from observed errors in the ablations. Earlier versions' answer errors can be analysed after their API runs.

### Checks on the final implementation

The final converter receives a mean table score of 100% across the 12 public tables. All 40 documents pass the metadata, length and probe checks. V12 builds **4,308 chunks**, with a largest public chunk of **515 characters**. Parsed query fields are all correct, retrieval is valid and nonempty for all 46 answerable questions, Recall@5 is 46/46, and rejection is 14/14. Combining those checks with the supplied answers gives a public automatic-points estimate of **75/75** for Tasks 1 through 4. The report and reflection are assessed separately.

An isolated source/data copy rebuilt its index from input and produced a 60-row CSV **within the 30-minute limit**, including interpreter startup, copying, document processing and index construction. The exact elapsed time is saved in `experiments/clean_offline/verification.json`. It copied no `.env`, virtual environment or prebuilt index. Its retrieved context hashes match the main offline experiment. The dependency environment was the existing Python interpreter, whose installed package versions are recorded in the manifest. Full generator runtime in a clean copy remains pending the user-run API check. The supplied CSV cannot establish whether the earlier full run met the 30-minute limit.

### Reproduction

Run these commands from the repository root using Python 3.10 or newer. The supplied `requirements.txt` already covers every imported third-party package.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe ablation.py --mode offline
.\.venv\Scripts\python.exe verify_submission.py
```

For the user-run API evaluation, store the existing key in a UTF-8 `.env` with a `DEEPSEEK_API_KEY` assignment. The following commands invoke the provided fixed generator and incur API charges. Every version starts from the input documents and writes its own results. The clean-copy API command has a 1,800-second subprocess timeout.

```powershell
.\.venv\Scripts\python.exe ablation.py --mode api --update-readme
.\.venv\Scripts\python.exe verify_submission.py --api
```

The first command writes all thirteen API ablations under `experiments/api/`, including tokens, estimated USD costs and runtime. Any generator failures are listed in `metrics.json` and cause a failing exit status. A selected version can be rerun with `--variants V12`. Use the full thirteen-version command when replacing the complete README table. Read the API summaries and add the observed answer-error analysis before submission. The second command runs the original `hw4.py` entry point in a temporary clean copy and saves its actual answers and console log under `experiments/clean_api/`. The supplied root `results.csv` remains the recorded earlier run. To create a new root result explicitly, run the normal assignment command below.

```powershell
.\.venv\Scripts\python.exe hw4.py --data-folder public_test --output results.csv
```

## Task 6 reflection

This is an editable draft. The first-person choices below are proposed views for personal review. Replace the bracketed prompts with your own position or experience before submission.

### What kind of person would you want to be in that world?

I would like to be someone people trust when the answer is uncertain. A capable agent may help me build a model or finish a report, but I would still be responsible for choosing the question and understanding the consequences. I hope to stay curious enough to change my mind and patient enough to listen to people who see a problem differently. [请确认这是否符合你想成为的人，也可以改成你更看重的身份。]

### Which of your current ambitions would still matter?

My interest in finance and technology would still matter because these fields affect how people take risks, obtain funding and plan their lives. I would want to understand those decisions well enough to improve a real service. A job title or a high output count would matter less than the quality of the problems I chose. Financial independence would still be meaningful if it gave me room to support people I care about and make choices freely. [请补充一个你目前确实在追求的目标，并说明它为什么值得继续追求。]

### What would you want to be known for beyond your productivity and professional achievements?

I would like friends and family to describe me as dependable. I want to be the person who remembers an important conversation, follows through on a promise and makes time when somebody needs help. Those things are easy to overlook when every week becomes a list of tasks. An agent could remind me to contact a friend. The decision to show up, and the attention I give that person, would still be mine. [请加入一个真实的人际关系例子，或改写为你希望别人记住的品质。]

### What are you willing to struggle for, even when an AI agent could make the struggle unnecessary?

I would still choose some difficult learning. Working through a proof, debugging a small program or practising how to explain an idea can reveal gaps that a finished answer hides. I would also want to work at physical health and relationships, where consistency has meaning beyond a quick outcome. I would use AI to get feedback and remove repetitive work while keeping enough of the effort to develop my own understanding. [请选择一项你真的愿意长期投入的事情，并补充原因。]

### What skills, qualities, or experiences would still make you valuable?

Judgement, empathy and the ability to ask a precise question would remain valuable. In finance, an impressive calculation can still rest on an unsuitable assumption. I want to become better at noticing that mismatch, checking evidence and explaining uncertainty in language other people can use. Experience outside a classroom would matter too. Listening to a client or working through a disagreement gives context that a neat technical description can miss. [请补充你想发展的一个具体能力，或一段真实的团队、工作、志愿服务经历。]

### If your value is no longer determined primarily by what you can do, how will you define who you are?

I would define myself through my commitments and the way I treat others. My identity could include being a learner, a friend, a family member and someone who takes responsibility for decisions. I would still care about doing good work, but I would want a sense of self that survives a slower week or a professional setback. The question I would ask is whether my choices reflect what I say I value. [请用自己的语言写出两到三个身份或承诺。]

### What should you start doing differently tomorrow?

Tomorrow I could start with a small routine. Before giving an important problem to an agent, I would write down my own understanding and one assumption that needs checking. After using the answer, I would record what I verified and what I still do not understand. I would also protect time for one activity whose value comes from participation, such as exercise or an uninterrupted conversation. A weekly review could help me see whether these choices are becoming habits. [请确认一个你明天就能做到的行动，补充时间、频率和检查方式。]

## Submission checklist

The handout asks for a public fork named `FTEC5660-HW4` and the repository link on Blackboard. Its deadline is 1 December at 23:59 HKT, and the last commit before that deadline is graded. The local `origin` inspected during preparation points to `https://github.com/hz0567/FTEC5660-HW4`, the course starter. The personal submission-fork URL still needs to be supplied by the student.

- [x] Keep `hw4.py`, `requirements.txt`, `ablation.py` and `verify_submission.py` together with the public input data.
- [x] Include this README's pipeline, measured retrieval ablations, analysis and editable reflection draft.
- [x] Save each retrieval version's CSV, exact retrieved contexts, metrics and input/dependency manifest under `experiments/offline/`.
- [x] Add `.gitignore` rules for `.env`, environments, bytecode and serialized index formats.
- [x] Complete an isolated-copy offline rebuild and retain its verification log.
- [ ] Run all API ablations, review `experiments/api/summary.csv`, and complete the API answer-error discussion.
- [ ] Run `verify_submission.py --api`, confirm 60 output rows, inspect failures if any, and confirm total time below 1,800 seconds.
- [ ] Fill in name, student ID and the seven personal-review prompts in the reflection.
- [ ] Publish the reviewed files to your own public fork, inspect the staged files for `.env` and indexes, and keep the repository public during grading.
- [ ] Enter your personal GitHub repository link on Blackboard before the deadline.

## 中文操作说明与待补项

本次已补齐离线消融、逐题结果、检索上下文、报告、反思草稿和干净副本检查脚本。当前 `hw4.py` 对应 V12，已有公开运行结果为 60/60。原 `results.csv` 的答案按公开标注重新核算后与文件中的判分一致。

你已经选择自行运行 API。下一步执行上面的两条 API 命令，补齐各版本答案准确率、token、费用和完整运行耗时。`--update-readme` 会更新带标记的实验表，API 之后仍需核对文字中的运行状态和错误分析。反思中的方括号是明确留给你补充的位置，提交前请改成自己的表达。

`experiments/clean_offline/` 的 CSV 是离线检索检查结果，其中有证据的题目将答案留空。完整生成器的输出会由 `verify_submission.py --api` 写入 `experiments/clean_api/results.csv`。GitHub 和 Blackboard 的最终提交也由你完成。
