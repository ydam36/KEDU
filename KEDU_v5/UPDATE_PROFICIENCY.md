# KEDU writing proficiency update
Source: 국립국어원, 2023년 한국어 학습자 말뭉치 구축 최종 보고서, 인쇄면 47–60쪽.
- Replace matching files in the existing Railway GitHub root (KEDU_cloud_railway/). Keep environment variables and /runtime volume unchanged.
- New sessions recommended. Existing saved reports are not retroactively scored.
- Topic selection and separate proficiency evaluation run only for summative tasks. Tribble scoring and formative pass threshold unchanged.
- Mapping 1/2 beginner, 3A/3B intermediate is a configurable project assumption, not official proficiency equivalence.
- Scores use provisional grade for cumulative conversion; final grade is adjusted independently, bounded 1–6. No official TOPIK/SKA equivalence. Single-task limitations are reported; insufficient evidence may return no grade.
- Descriptors and anchors are summaries of source tables. TOPIK constructs are reference only, no additional scoring.
- Tests: python -m unittest -v test_writing_proficiency. Live LLM/Railway integration not tested.
