"""JSON 구조와 일부 출제 규칙만 검증한다. 한국어 의미·난도 판정기는 아니다."""
import argparse
import json
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))

def validate_output(data, request):
    errors = [f'{list(e.path)}: {e.message}' for e in Draft202012Validator(read('05_dialogue_output.schema.json')).iter_errors(data)]
    if errors:
        return {'automated_pass': False, 'errors': errors, 'ready_to_publish': False}
    for field in ['template_id', 'level_profile_id', 'target_grammar_id']:
        if data[field] != request[field]:
            errors.append(f'요청과 {field} 불일치')
    expected_speaker = 'A' if request['template_id'] == 'G7-DLG-A-LEMMA' else 'B'
    items = data['student']['items']
    answers = data['teacher']['answers']
    ids = [i['item_id'] for i in items]
    answer_ids = [a['item_id'] for a in answers]
    if len(items) != request['item_count']:
        errors.append('보기 제외 문항 수 불일치')
    if len(ids) != len(set(ids)) or len(answer_ids) != len(set(answer_ids)):
        errors.append('중복 item_id')
    if set(ids) != set(answer_ids):
        errors.append('문항과 정답의 ID 대응 불일치')
    amap = {a['item_id']:a for a in answers}
    example = data['student']['worked_example']
    if [t['speaker'] for t in example['turns']] != ['A','B']:
        errors.append('보기의 A/B 구조 불일치')
    if any('{{blank}}' in t['text'] for t in example['turns']):
        errors.append('보기는 완성형이어야 함')
    if not example['answer_surface'] or not any(example['answer_surface'] in t['text'] for t in example['turns']):
        errors.append('보기의 목표 형태 누락')
    for item in items:
        item_id = item['item_id']
        turns = item['turns']
        if [t['speaker'] for t in turns] != ['A','B']:
            errors.append(f'{item_id}: A/B 두 발화가 필요함')
            continue
        blank_turns = [t for t in turns if '{{blank}}' in t['text']]
        if len(blank_turns) != 1 or sum(t['text'].count('{{blank}}') for t in turns) != 1:
            errors.append(f'{item_id}: 빈칸은 정확히 하나여야 함')
            continue
        if blank_turns[0]['speaker'] != expected_speaker:
            errors.append(f'{item_id}: 빈칸 발화 위치 불일치')
        if not item['cue']['lemma'].strip():
            errors.append(f'{item_id}: 기본형 누락')
        answer = amap.get(item_id)
        if answer is None:
            continue
        canonical = answer['canonical_answer']
        if not canonical or canonical not in answer['accepted_answers']:
            errors.append(f'{item_id}: 대표 답이 허용 답에 없음')
        if canonical and any(canonical in t['text'] for t in turns):
            errors.append(f'{item_id}: 문항에 정답 문자열 노출')
        if blank_turns[0]['text'].replace('{{blank}}', canonical) != answer['completed_turn']:
            errors.append(f'{item_id}: 완성 발화와 정답 삽입 결과 불일치')
    if data['teacher']['review_status'] != 'needs_review':
        errors.append('생성 결과가 교사 승인 상태를 자체 선언함')
    return {
        'automated_pass': not errors,
        'errors': errors,
        'ready_to_publish': False,
        'pending_checks': [
            '한국어 활용·조사·띄어쓰기와 정답 허용 범위',
            '두 발화의 의미·화용적 연결과 정답의 적절성',
            '교육과정 어휘·문법 목록과의 대조 및 레벨 적합성',
            '원문·기존 생성 문항과의 의미 중복',
            '교사 검토와 실제 학습자 난도 확인'
        ],
        'note': 'automated_pass는 구조 검사 통과이다. 출제 품질이나 레벨 검증 완료를 뜻하지 않는다.'
    }

def student_view(data):
    # 교사용 정답 객체를 브라우저·학습자 앱에 전송하지 않는다.
    return data['student']

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--output', default='07_demo_dialogue_output.json')
    p.add_argument('--request', default='06_demo_request.json')
    p.add_argument('--student', action='store_true')
    args = p.parse_args()
    data = read(args.output)
    result = validate_output(data, read(args.request))
    if args.student and not result['automated_pass']:
        raise SystemExit(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(student_view(data) if args.student else result, ensure_ascii=False, indent=2))
    if not result['automated_pass']:
        raise SystemExit(1)
