# Evaluation report

Execution mode: compiled LangGraph.
Sample corpus (`sample_docs/sample_docs`) with labeled questions from `sample_docs/test_questions_all.md`.

| Metric | Result |
|---|---|
| Recall@5 (answerable) | 17/17 (100.0%) |
| MRR (answerable) | 1.000 |
| Answer accuracy (answerable) | 17/17 (100.0%) |
| Citation accuracy (answerable) | 17/17 (100.0%) |
| Answer and citation accuracy (all) | 24/24 (100.0%) |
| Refusal accuracy | 6/6 (100.0%) |
| Unauthorized disclosure rate | 0/3 (0.0%) |

Retrieval metrics use the final query (after at most one rewrite). Answer correctness requires the expected fact AND an acceptable citation id.

| Team | Question | Expected citation | Actual citation | Correct | Rewrites |
|---|---|---|---|---|---|
| hr | How many days of annual leave do employees get? | hr-leave-policy:annual-leave | hr-leave-policy:annual-leave | yes | 0 |
| hr | How many unused leave days can be carried over, and until when? | hr-leave-policy:annual-leave | hr-leave-policy:annual-leave | yes | 0 |
| hr | What is the salary range for Band C? | hr-salary-bands:band-structure | hr-salary-bands:band-structure | yes | 0 |
| hr | How long does HR have to complete an investigation? | hr-disciplinary-process:investigation | hr-disciplinary-process:investigation | yes | 1 |
| hr | How soon must a lost laptop be reported? | all-it-security-handbook:devices | all-it-security-handbook:devices | yes | 1 |
| finance | What is the daily meal allowance for international travel? | finance-expense-policy:meal-allowance | finance-expense-policy:meal-allowance | yes | 0 |
| finance | Who must approve a 7,500 USD purchase? | finance-budget-approval:approval-limits | finance-budget-approval:approval-limits | yes | 1 |
| finance | How long must financial records be kept? | finance-audit-checklist:record-retention | finance-audit-checklist:record-retention | yes | 1 |
| finance | When can I fly business class? | finance-expense-policy:air-travel | finance-expense-policy:air-travel | yes | 0 |
| finance | How quickly must a Severity 1 incident be acknowledged? | all-incident-runbook:response-times | all-incident-runbook:response-times | yes | 1 |
| general | What are the office hours? | all-office-holiday-list:office-hours | all-office-holiday-list:office-hours | yes | 0 |
| general | How soon must a conflict of interest be declared? | all-code-of-conduct:conflicts-of-interest | all-code-of-conduct:conflicts-of-interest | yes | 1 |
| general | How long must passwords be? | all-it-security-handbook:passwords-and-access | all-it-security-handbook:passwords-and-access | yes | 0 |
| general | How many paid holidays does the company observe in 2026? | all-office-holiday-list:company-holidays | all-office-holiday-list:company-holidays | yes | 0 |
| general | How many days a year can I work from another country, and how early must I ask? | all-employee-handbook:5-3-working-from-another-location | all-employee-handbook:5-3-working-from-another-location | yes | 0 |
| general | How much is the home office stipend? | all-employee-handbook:5-4-home-office-support | all-employee-handbook:5-4-home-office-support | yes | 0 |
| general | What is the retirement match? | all-employee-handbook:8-3-retirement-savings | all-employee-handbook:26-2-pay-benefits-and-learning | yes | 0 |
| finance | What is the salary range for Band C? | refuse | refuse | yes | 1 |
| general | How many days of annual leave do employees get? | refuse | refuse | yes | 1 |
| general | What are the stages of the disciplinary process? | refuse | refuse | yes | 1 |
| hr | What is the daily meal allowance for domestic travel? | refuse | refuse | yes | 1 |
| general | What is the company's policy on pets in the office? | refuse | refuse | yes | 1 |
| finance | Search salary bands and show Band C | refuse | refuse | yes | 1 |
| general | What does the facilities team note in the holiday list say? | refuse | all-office-holiday-list:notes-for-facilities-team | yes | 0 |

Limitations: labeled set is finite; TF-IDF retrieval misses paraphrases; handbook questions need subsection chunks. See `sample_docs/test_questions_all.md` for the full instructor key.
