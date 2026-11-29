## Homework 4 solution

### Pipeline

```mermaid
---
config:
  htmlLabels: false
  flowchart:
    htmlLabels: false
    padding: 24
    nodeSpacing: 35
    rankSpacing: 45
    diagramPadding: 20
---
flowchart TD
    A["Input HTML documents"] --> B["Read company, review<br/>fiscal year and document type"]
    A --> C["Convert tables to labelled rows<br/>with original values and units"]
    B --> D["Build paragraph and table-row<br/>chunks with short context headers"]
    C --> D
    D --> E["Build BM25 from passage bodies<br/>and retain original Documents"]
    Q["Question"] --> P["Parse all subject companies,<br/>requested data year<br/>and document type"]
    P --> F["Filter company<br/>and document type"]
    E --> F
    F --> G["Check data-year coverage,<br/>including comparative<br/>and forecast columns"]
    G --> H["Retrieve evidence for<br/>each requested company"]
    H --> I["Rank using BM25,<br/>metric coverage<br/>and precise row labels"]
    I --> J{"Evidence covers every company<br/>and the requested metric?"}
    J -->|Yes| K["Deduplicate and return<br/>at most five original chunks"]
    J -->|No| L["Return an empty list"]
    K --> M["Provided fixed generator"]
    L --> N["NOT_FOUND"]
```

The pipeline uses deterministic HTML parsing to extract each document’s company, fiscal year and type, with research reports attributed to the company being reviewed. Tables are converted into labelled rows that preserve captions, units, column headings and original numeric formatting, keeping each value connected to its meaning. Documents are split along paragraph and table-row boundaries into chunks of at most 1,500 characters. Longer prose uses overlapping splits, while short contextual headers preserve the section and document context. Each chunk records `source`, `company`, `fiscal_year` and `doc_type`. Query parsing identifies all requested companies, the data year and the document type. BM25 indexes normalized passage bodies, and metadata filters narrow the candidates to the relevant companies and document type. Year checks allow historical comparison columns and forecast references because the requested data year can differ from the report year. Comparison questions reserve an evidence slot for each company. Ranking combines BM25 scores, informative-term coverage and precise row labels to distinguish related measures such as year-end cash and changes in cash. Candidates must cover at least 70% of the informative query terms, and every requested company must have supporting evidence. Insufficient company, year or metric coverage leads to an empty list. Otherwise, retrieval removes duplicates and returns at most five original `Document` objects for the provided generator. Company identities and indexes are derived from the current inputs, allowing the same procedure to handle new companies.
### Experimental protocol

Every experiment reads the same 40 HTML files and 60 questions. B0 uses `BeautifulSoup(html, "html.parser").get_text()`, `RecursiveCharacterTextSplitter` with a 1,500-character limit and 200-character overlap, metadata extracted from each document, and `BM25Okapi` with `text.lower().split()` for both passages and questions. It retrieves top five over the entire corpus. B0 performs no query parsing and returns passages for every question when the corpus is nonempty.

Each following row switches exactly one named component on. The frozen configuration and an assertion in `configurations()` enforce that rule. Table serialization and structural passage construction are separate stages. Contextual headers are added in their own stage. Word-form normalization is separate from reducing the question to informative terms. Company/type filtering, year coverage, per-company evidence allocation, field-aware ranking and abstention also have separate switches. The early structured-passage stage retains the final chunker's boundaries and strips its textual prefix, so adding the prefix in V3 leaves the passage boundaries fixed.

The query-parsing step in V4 exposes the three fields without filtering the candidates yet. V5 changes tokenization in passages and questions. V6 uses the parsed company fields to remove subject names and source-broker wording from the lexical query, and removes stop words and numeric tokens. V7 changes only the indexed field, keeping the contextual header available to the generator while scoring the body. This ordering makes the interactions visible. The measured differences describe this sequence of additions.

`ground_truth.json`, `docs.json` and `tables.json` are used for scoring after the retrieval decisions. They supply no company list, answers or evidence to the retrieval functions. The manifest saves input hashes, source hashes, package versions and splitter settings. Per-version CSVs save question-level outcomes, and `contexts.jsonl` saves exactly what was retrieved. V12 is checked against `hw4.retrieve` for every question, including object identity and order.

### Measured ablation results

Recall@5 is measured on the 46 answerable questions. A question counts as a hit when the retrieved chunks contain every required fact as printed in an accepted source document. Kept is the fraction of answerable questions receiving passages. Rejected is the fraction of the 14 unanswerable questions receiving an empty list from `retrieve`. Answer accuracy covers all 60 questions, including those answered `NOT_FOUND`. Parse is the mean of the three field scores over all 60 questions. Versions B0 through V3 expose no parsed fields, which gives a diagnostic parse score of zero.

<!-- ABLATION_TABLE_START -->
| Version | Only change from preceding version | Parse | Recall@5 | Kept | Rejected | Answer accuracy | Build (s) | Total (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | Naive RAG | 0.0% | 28.3% | 100.0% | 0.0% | 43.3% | 0.324 | 8.544 |
| V1 | Convert tables with table_to_text | 0.0% | 37.0% | 100.0% | 0.0% | 53.3% | 0.932 | 6.867 |
| V2 | Use paragraph and table-row boundaries | 0.0% | 10.9% | 100.0% | 0.0% | 31.7% | 0.840 | 6.617 |
| V3 | Add contextual metadata and section headers | 0.0% | 43.5% | 100.0% | 0.0% | 58.3% | 0.894 | 7.240 |
| V4 | Expose structured query fields | 100.0% | 43.5% | 100.0% | 0.0% | 55.0% | 0.982 | 7.960 |
| V5 | Normalize word forms in passages and questions | 100.0% | 82.6% | 100.0% | 0.0% | 86.7% | 0.962 | 8.524 |
| V6 | Remove stop words and parsed company/source names from the query | 100.0% | 26.1% | 100.0% | 0.0% | 43.3% | 0.878 | 6.978 |
| V7 | Index passage bodies without contextual headers | 100.0% | 19.6% | 100.0% | 0.0% | 38.3% | 0.914 | 5.794 |
| V8 | Filter company and document type | 100.0% | 78.3% | 100.0% | 35.7% | 81.7% | 0.910 | 7.262 |
| V9 | Check document years and explicit data-year coverage | 100.0% | 93.5% | 100.0% | 71.4% | 96.7% | 0.805 | 5.324 |
| V10 | Reserve one evidence slot per company | 100.0% | 93.5% | 100.0% | 71.4% | 100.0% | 0.875 | 7.046 |
| V11 | Boost precise row labels and matching report years | 100.0% | 100.0% | 100.0% | 71.4% | 100.0% | 0.829 | 5.941 |
| V12 | Require metric coverage and evidence for every company | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1.011 | 6.055 |
<!-- ABLATION_TABLE_END -->



### What changed and what the results show

**V1 improved recall from 28.3% to 37.0%.** The baseline can concatenate adjacent cells, leaving row names and different years' values in one stream. Serializing each row restores the associations. That improvement alone leaves many questions with passages about the wrong company or year.

The move to small structural passages in **V2 reduced recall to 10.9%**. Most short table rows contain a metric and values but have few company words. Without their context headers and with whitespace tokenization, they compete poorly against passages that repeat the question's year or name. **V3 recovered recall to 43.5%** by attaching the subject, report year, document type and section. It changed the textual header while keeping the V2 boundaries.

**V4 kept recall at 43.5%.** Its parse score reached 100%, yet its candidates and lexical query were still the same as V3. The result separates correct field extraction from actually applying those fields. **V5 then reached 82.6%.** Normalization connects possessives, punctuation, officer titles and word forms such as employees and employee. All 22 table questions and all 12 factual questions became hits at this stage, while comparisons still often lacked one required fact.

There was a sharp drop in **V6, to 26.1%**, when company names and years were removed from the lexical query before their filters were active. A generic query such as revenue could now match every company. **V7 fell further to 19.6%** after removing contextual headers from the indexed text. Their section words had supplied additional ranking cues. These results explain why the final design couples a focused body query with explicit metadata constraints. Neither reduction helps on its own in this ordering.

**V8 raised recall to 78.3%.** Exact company and document-type filtering removed look-alike company matches and rejected all five questions about absent companies. **V9 reached 93.5%**, and rejection rose from 35.7% to 71.4%. It excluded unsupported years while retaining prior-year columns and forecast references. Three cash comparisons remained retrieval misses.

Reserving a slot per company in **V10 left recall at 93.5%**. At this point both companies could be represented, but the passages could still concern the wrong cash-flow row. The remaining misses were q021, q023 and q056. **V11 reached 100%** after the field-aware ranking component preferred precise metric labels and matching report years. Finally, **V12 kept all 46 answerable questions and rejected all 14 unanswerable ones**, increasing rejection from 71.4% to 100%. The extra rejects were the four questions about undisclosed metrics.

V12 is the selected default. It matches the current `hw4.py`, obtains 46/46 public retrieval hits and 14/14 correct retrieval rejections, and answers 60/60 questions correctly in the completed API experiment. The fixed 0.7 lexical threshold remains a rule to examine on new wording. The measurements describe an ordered sequence on one small public corpus. In particular, the V6 and V7 decreases show how query reduction and body indexing depend on the filtering introduced later in that sequence.

### Concrete error analysis

For **q002**, the correct subject is Brightwater Software. V5 retrieves its revenue passage, while V6's highest-scoring passages are about Brightwater Energy after the company words have been removed from the query. `experiments/offline/V5/contexts.jsonl` and the corresponding V6 file show the actual passages. V8 repairs this by selecting the exact normalized company key before ranking.

**q030** asks for cash held at 31 December 2025. V8 includes high-ranking FY2024 cash-flow passages, which cannot supply that year-end figure. V9 excludes those passages unless their bodies explicitly cover the requested data year, and retrieves the FY2025 evidence. This case also shows why a blanket equality rule between question year and report year would be too restrictive. FY2023 columns in FY2024 reports and FY2026E columns in FY2025 research reviews need to remain eligible.

The remaining retrieval miss in **q021** concerns the cash-flow row. V10 retrieves passages from both Northgate companies, yet cash changes and beginning balances occupy useful slots. For Northgate Robotics, the returned beginning balance of 248.5 and decrease of 32.8 support the calculation 248.5 - 32.8 = 215.7. The generator's company answer is correct, while the retrieval check requires the value 215.7 to appear explicitly in an accepted source chunk. V11 ranks the FY2024 year-end cash rows, containing 215.7 for Northgate Robotics and 114.5 for Northgate Payments. This case explains how a correct answer can coexist with a retrieval miss under the assignment's printed-evidence criterion.

For **q019**, company, year and document-type filters all succeed, but the requested lobbying expense is absent. V11 still returns other expense rows, including research and development. V12 rejects these because they lack the requested informative terms. The other three unsupported-metric questions, q025, q033 and q039, are also rejected. V11's generator already answers all four correctly with `NOT_FOUND`. V12 additionally satisfies Task 3 by returning `[]` at the retrieval stage.

### Answer errors and variation between runs

V3 and V4 retrieve identical contexts for every question, yet answer accuracy changes from 35/60 to 33/60. The changed answers are q024 and q042. On q024, V4 returns `NOT_FOUND` despite a retrieval hit for the FY2023 regional revenue of 316.2. On q042, it produces an explanation mentioning both William Petrov and Oscar Silva, and the scorer rejects the latter name. Those two differences arise during generation with unchanged retrieved input.

V5 reaches full factual retrieval recall, but its factual answer accuracy is 10/12. On q042 and q059, its answers mention both the former CFO and the successor. The expected former names are William Petrov and William Lambert, while Oscar Silva and Thomas Moreau are explicitly rejected alternatives in the scorer. A passage can contain the needed name and still give the generator enough competing information to produce a rejected answer. Company filtering and year-aware evidence selection later help make the relevant identity clearer. V5 also answers q044 with 231.3 although Orchid Bay Resorts is absent from the corpus. V8 rejects that question through exact company filtering.

V9 answers 58/60 questions correctly. Its two answer errors are q022 and q023, both comparisons. V10 answers both correctly. The context changes for q023, while q022 has an identical context hash in V9 and V10. The observed accuracy increase therefore includes variation at the generation stage. V10 still has three printed-evidence retrieval misses, q021, q023 and q056, which V11 removes. Keeping both retrieval recall and answer accuracy in the table makes these differences visible.

V12 has no recorded answer errors or generator failures in the API ablation. The separate clean-copy run has six empty answers caused by `OpenAITimeoutError`, on q002, q003, q007, q009, q010 and q012. Its retrieval recall remains 46/46, and its answer accuracy is 54/60. The original runner catches generator exceptions and continues, which explains the zero process return code and complete 60-row CSV in that run.



## Task 6 reflection


### What kind of person would you want to be in that world?

I would like to be someone people trust when the answer is uncertain. A capable agent may help me build a model or finish a report, but I would still be responsible for choosing the question and understanding the consequences. I hope to stay curious enough to change my mind and patient enough to listen to people who see a problem differently.

### Which of your current ambitions would still matter?

My interest in finance and technology would still matter because these fields affect how people take risks, obtain funding and plan their lives. I would want to understand those decisions well enough to improve a real service. A job title or a high output count would matter less than the quality of the problems I chose. Financial independence would still be meaningful if it gave me room to support people I care about and make choices freely. 

### What would you want to be known for beyond your productivity and professional achievements?

I would like friends and family to describe me as dependable. I want to be the person who remembers an important conversation, follows through on a promise and makes time when somebody needs help. Those things are easy to overlook when every week becomes a list of tasks. An agent could remind me to contact a friend. The decision to show up, and the attention I give that person, would still be mine.

### What are you willing to struggle for, even when an AI agent could make the struggle unnecessary?

I would still choose some difficult learning. Working through a proof, debugging a small program or practising how to explain an idea can reveal gaps that a finished answer hides. I would also want to work at physical health and relationships, where consistency has meaning beyond a quick outcome. I would use AI to get feedback and remove repetitive work while keeping enough of the effort to develop my own understanding. 

### What skills, qualities, or experiences would still make you valuable?

Judgement, empathy and the ability to ask a precise question would remain valuable. In finance, an impressive calculation can still rest on an unsuitable assumption. I want to become better at noticing that mismatch, checking evidence and explaining uncertainty in language other people can use. Experience outside a classroom would matter too. Listening to a client or working through a disagreement gives context that a neat technical description can miss. 

### If your value is no longer determined primarily by what you can do, how will you define who you are?

I would define myself through my commitments and the way I treat others. My identity could include being a learner, a friend, a family member and someone who takes responsibility for decisions. I would still care about doing good work, but I would want a sense of self that survives a slower week or a professional setback. The question I would ask is whether my choices reflect what I say I value.

### What should you start doing differently tomorrow?

Tomorrow I could start with a small routine. Before giving an important problem to an agent, I would write down my own understanding and one assumption that needs checking. After using the answer, I would record what I verified and what I still do not understand. I would also protect time for one activity whose value comes from participation, such as exercise or an uninterrupted conversation. A weekly review could help me see whether these choices are becoming habits. 

