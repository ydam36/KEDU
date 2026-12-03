# K-EDU 쓰기 코칭

기존 세종 교재 학습을 보존하면서 학습자 원문 → 영역별 피드백 → 재작성 → 교사 검토를 연결한 연구용 확장입니다. **실서비스 반영 전 코드이며 모델의 채점 정확도를 검증했다는 뜻은 아닙니다.**

## 기존 앱에서 사용

이 폴더는 `KEDU_cloud_railway/coaching`과 `KEDU_v4_full/coaching`에 동일하게 들어 있습니다. Railway가 사용하는 기존 Root Directory를 유지하세요. 두 앱의 `web/app.py`에 연결 코드가 반영되어 있습니다.

- `/`: 기존 교재 학습과 개선된 결과 화면
- `/coaching/`: 자유 쓰기, 생활 계획, 논증문 코칭
- `/coaching/teacher`: 교사의 항목별 판단, 수정안 수용·기각·변경
- 모델: 기존 `config.settings.get_llm()`과 `OPENAI_API_KEY`, `OPENAI_MODEL` 재사용
- 원문/평가/재작성/검토: 기존 `KEDU_RUNTIME_DIR` 아래 `coaching/coaching.sqlite3`에 별도 저장
- 새 환경변수 `KEDU_TEACHER_TOKEN`: 교사 검토 화면용 별도 키. 비워 두면 교사 API는 닫힙니다.
- `KEDU_ENABLE_AI=0`이면 유료 모델 호출 없이 고정 시연 또는 검토 대기만 가능합니다. 호스트 연결의 기본값은 기존 API 키가 있으면 활성화입니다.
- 기존 HTTP Basic 로그인과 POST 요청 Origin 검사는 유지됩니다. 새 기록 소유 토큰은 `X-KEDU-Owner-Token`, 교사 키는 `X-KEDU-Teacher-Token`을 사용해 Basic 인증과 충돌하지 않습니다.

`KEDU_v4`는 원래부터 화면과 PDF 파일만 있는 부분 수정 폴더입니다. 독립 배포 루트로 사용하지 마세요. 포함된 화면 파일 4개는 두 완전한 앱 중 하나와 함께 사용합니다.

## 독립 실행

Python 3.11 이상에서 이 폴더를 작업 디렉터리로 사용합니다.

```bash
python -m pip install -r requirements.txt
python -m uvicorn kedu_coaching.server:app --host 127.0.0.1 --port 8000
```

`http://127.0.0.1:8000/?demo=1`에서 고정 시연을 확인합니다. 기본값은 모델 미호출입니다. `.env.example`은 설정 목록이며 자동으로 읽히지 않습니다. 셸 또는 배포 서비스의 환경변수로 설정하세요. 독립 실행을 외부에 공개하려면 기존 앱과 같은 인증 프록시를 붙이세요.

자유 입력을 분석하려면 서버에 `KEDU_ENABLE_AI=1`, `KEDU_LLM_API_KEY`, 해당 계정에서 사용할 수 있는 `KEDU_LLM_MODEL`, `KEDU_APP_TOKEN`을 설정합니다. 모델이 JSON Schema를 지원하지 않으면 `KEDU_LLM_FORMAT=json_object`로 설정하고 서버 검증을 유지합니다. 키는 학습자 화면에 보내지 않습니다.

## 데이터 다시 만들기

```bash
python -m tools.fetch_public_data --output data/raw
python -m tools.import_corpora --data data
python -m tools.import_textbooks data/raw/textbooks/concept_all_metadata.json --data data
```

이미 있는 파일은 내려받기 단계에서 바꾸지 않습니다. `--refresh`는 새로운 데이터 버전을 의도적으로 가져올 때만 사용하세요. 파일 해시와 임포트 보고서를 함께 보존합니다. 통합 메타데이터만 인덱싱하며 권별 파일은 원본 보관용입니다.

현재 데이터는 교재 1,265개 개념, KoLLA 1,418개 문장, L2K-ARG 484편입니다. L2K 점수는 363편에만 연결합니다. KoLLA v2 점수 CSV의 열-글 대응을 추측하지 않으며, 그 점수는 별도 미연결 파일로 보존합니다.

## 검증과 시연 파일 생성

```bash
python -m unittest discover -s tests -v
python -m tools.build_preview --output docs/K-EDU_preview.html
```

호스트 통합 테스트는 완전한 앱의 `coaching/` 폴더에서 실행합니다. 모델 응답은 테스트 더블로 대체하고 실제 인증·Origin 검사·라우팅·기록 보존을 검사합니다. API를 통한 실제 모델 응답 품질이나 Railway 운영 환경을 검증하는 테스트는 아닙니다.

새 코칭의 기본 흐름은 검증 가능한 서버 단계로 작성했습니다. 기존 교재 앱은 원래 LangGraph 워크플로를 유지합니다. `KEDU_ENGINE=langgraph` 옵션은 새 코칭 흐름을 한 노드로 감싸는 연결용 옵션이며, 추가 자율 에이전트가 있는 것으로 설명하지 마세요.

## 화면과 판단 원칙

상단 요약 3항목 → 어휘 → 문법·표기 → 쓰기 → 다시 쓰기 순서입니다. 목표 판정은 O/X/확인 필요이고, 기존 수치 점수는 임의로 O/X로 환산하지 않습니다. 수정 예시와 어휘 설명은 접혀 있습니다. 결과 JSON 내보내기에는 원문과 이전 결과를 포함합니다.

다시 쓰기에서는 세션을 시작할 때 저장한 과제 조건을 재사용합니다. 예전 과제의 ‘3문장’이나 ‘5~7문장’ 조건을 새 기본값으로 바꾸지 않습니다. 새 생활 계획 과제는 ‘5문장 이상, 상한 없음’을 안내하며, 문장 수 추정만으로 자동 감점하지 않습니다.

관련 연구 범위와 자료 분류는 저장소의 `docs/K-EDU_implementation_guide.md`를 참고하세요. 공개 데이터의 출처와 이용 조건은 `NOTICE_DATA.md`에 기록했습니다.
