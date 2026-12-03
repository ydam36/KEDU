"""모델 호출 전, 선택한 명세와 레벨 조건으로 입력을 조립하는 예제. API 호출 없음."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))

def build(request, allow_demo=False):
    profile = request['level_profile']
    if not profile.get('teacher_approved') and not (allow_demo and request.get('mode') == 'demo'):
        raise ValueError('교육과정과 레벨 프로필을 먼저 확정해야 합니다. 설명용 실행에는 --demo를 사용하세요.')
    if request['level_profile_id'] != profile['profile_id']:
        raise ValueError('요청과 레벨 프로필 ID가 다릅니다.')
    if request['item_count'] < 1:
        raise ValueError('문항 수는 1 이상이어야 합니다.')
    templates = read('02_capture_blueprints.json')['blueprints']
    template = next(t for t in templates if t['template_id'] == request['template_id'])
    if template['template_id'] not in ['G7-DLG-A-LEMMA', 'G7-DLG-B-LEMMA']:
        raise ValueError('이 실행 예제는 G7 대화 빈칸 두 변형만 지원합니다. 다른 유형은 해당 출력 스키마를 구현하세요.')
    if request['template_version'] != template['version']:
        raise ValueError('템플릿 버전이 다릅니다.')
    gid = request['target_grammar_id']
    if gid not in profile['introduced_grammar_ids']:
        raise ValueError('학습 이력에 없는 목표 문법입니다.')
    # 이 초안에서 검토한 호환 문법은 각 캡처의 문법 하나이다.
    if gid != template['source_target_grammar']:
        raise ValueError('이 문법과 템플릿 조합은 아직 검토하지 않았습니다. 호환성 검토 후 명세를 확장하세요.')
    grammar = next(g for g in read('04_grammar_cards_demo.json')['cards'] if g['grammar_id'] == gid)
    reference = read('07_demo_dialogue_output.json')
    system = (
        '한국어 교육용 문제를 작성한다. 선택된 템플릿의 fixed와 invariants를 지킨다. '
        '지정된 주제와 목표 문법으로 새 보기와 새 문항을 작성한다. '
        '학습자에게 제시되는 부분은 student, 정답과 해설은 teacher에 기록한다. '
        '문항의 빈칸은 {{blank}}로 표시하고, 기본형은 cue.lemma에 기록한다. '
        '보기는 완성된 대화이고 새 문항 수에 포함하지 않는다. '
        '참조 문항을 복제하지 말고 인물 이름만 바꾸는 방식도 피한다. '
        '정답을 채운 뒤 A와 B가 자연스럽게 이어지는지 확인한다. '
        'teacher.review_status는 반드시 needs_review로 둔다. '
        '공식 등급이 지정되지 않은 데모를 검증된 레벨 문항이라고 서술하지 않는다.'
    )
    return {
        'system': system,
        'user': {
            'template': template,
            'level_profile': profile,
            'grammar_card': grammar,
            'generation_request': {k:v for k,v in request.items() if k != 'level_profile'},
            'reference_example': reference if request['template_id'] == reference['template_id'] else None,
            'do_not_repeat': [t['text'] for i in reference['student']['items'] for t in i['turns']]
        },
        'output_schema': read('05_dialogue_output.schema.json'),
        'integration_note': 'API별 structured output 지원 범위에 맞춰 스키마를 연결한다. 전체 스키마 검증과 문항 수 검증은 서버에서 다시 수행한다.'
    }

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--request', default='06_demo_request.json')
    p.add_argument('--demo', action='store_true')
    args = p.parse_args()
    print(json.dumps(build(read(args.request), args.demo), ensure_ascii=False, indent=2))
