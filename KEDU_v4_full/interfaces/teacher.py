import json


def show(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def teacher_instruction():
    while True:
        value = input('[Teacher] 학습 목표: ').strip()
        if value:
            return value


def handle_teacher(payload):
    print('\n===== Teacher Review =====')
    print(payload.get('message', ''))
    if payload.get('validation_error'):
        print(payload['validation_error'])
    for key in ('task', 'evaluation', 'explanation', 'report'):
        if key in payload:
            show(payload[key])
    allowed = payload['allowed_decisions']
    while True:
        decision = input(f'결정 ({" / ".join(allowed)}): ').strip()
        if decision in allowed:
            return {'decision': decision, 'reason': input('검토 의견 (선택): ').strip()}
