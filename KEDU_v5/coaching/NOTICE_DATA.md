# 자료 출처와 버전

이 프로젝트의 코드와 자료는 각각의 출처 및 이용 조건을 구분해서 관리합니다. 아래 공개 말뭉치를 기존 모델에 재학습한 것이 아니라, 허용한 참고 사례를 검색해 분석 입력에 함께 넣도록 연결했습니다.

| 자료 | 실제 사용 파일 | 출처와 이용 조건 |
| --- | --- | --- |
| 세종 교재 개념 DB | 사용자가 제공한 8개 JSON, 통합본 1,265개만 인덱싱 | 사용자가 구축한 교재 기반 자료. 원 교재의 권리는 별도이며 서비스 공개 범위는 해당 이용 권한에 따릅니다. |
| KoLLA v2 | M2와 FB/FI/HB/HI 점수 CSV | https://zenodo.org/records/16908784 ; 배포 메타데이터의 GPL-3.0-or-later 조건을 확인하고 출처를 유지합니다. |
| L2K-ARG | JSONL, writing scores CSV, C-test CSV, rubric PDF, README | https://github.com/NLPxL2Korean/L2K-ARG ; 원 저장소 표기 CC BY-NC-SA 4.0. 비영리 연구와 상업 서비스의 이용 범위를 구분해야 합니다. |

KoLLA 프로젝트 설명: https://kaist-mlplab.github.io/korean-learner-corpus/

L2K-ARG의 원 루브릭: https://github.com/NLPxL2Korean/L2K-ARG/blob/main/writing_scoring_rubric.pdf

KoLLA는 Zenodo record 버전을 고정했습니다. L2K-ARG 파일은 저장소 main에서 받은 시점의 스냅샷이며 영구 커밋 고정 URL은 아닙니다. 내려받은 파일별 SHA-256은 `data/raw/download_manifest.json`에 보존했습니다. 같은 자료로 연구를 재현하려면 파일과 해시를 함께 보관하세요.

L2K-ARG 원 루브릭과 프로젝트의 새 논증문 코칭 루브릭은 구분합니다. 원 루브릭의 분량 단위 ‘줄’을 새 과제의 ‘문장’으로 바꿔 채점하지 않습니다. 새 0~3점 초안 루브릭은 원 30점 점수와 비교·합산할 수 없습니다.

`data/demo/plan_demo.json`은 가상의 학습자 글과 수작업 피드백입니다. 공개 말뭉치의 실제 사람 채점이나 실시간 AI 평가로 발표하지 마세요.
