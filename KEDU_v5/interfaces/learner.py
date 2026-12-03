import json


def handle_learner(payload):
    print('\n===== Learner =====')
    print(payload.get('message', ''))
    if payload.get('validation_error'):
        print(payload['validation_error'])
    if payload['type'] == 'learner_review':
        print(json.dumps(payload['review'], ensure_ascii=False, indent=2))
        while input('복습 완료 후 yes 입력: ').strip().lower() != 'yes':
            pass
        return {'confirmed': True}
    if payload['type'] != 'learner_response':
        raise ValueError('Unknown learner interrupt')
    answers = {}
    for i, item in enumerate(payload['task']['items'], 1):
        print(f'\nQ{i}. {item["instruction"]}')
        stimulus = item.get('stimulus')
        print(stimulus if isinstance(stimulus, str) else json.dumps(stimulus, ensure_ascii=False, indent=2))
        options = item.get('options') or []
        for j, option in enumerate(options, 1):
            print(f'{j}. {option}')
        while True:
            print('여러 줄로 작성하세요. /done 입력 시 제출, /skip 미응시')
            lines = []
            while True:
                line = input()
                if line == '/done': break
                if line == '/skip' and not lines:
                    lines = ['/skip']; break
                lines.append(line)
            answer = '\n'.join(lines).strip()
            if answer == '/skip':
                break
            if not answer:
                answers[item['item_id']] = None
                break
            if options:
                if not answer.isdecimal() or not 1 <= int(answer) <= len(options):
                    print('보기 번호를 입력하세요.')
                    continue
                answer = options[int(answer)-1]
            answers[item['item_id']] = answer
            break
    return {'answers': answers}
