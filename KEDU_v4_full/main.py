import argparse
import os
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from interfaces.teacher import teacher_instruction, handle_teacher
from interfaces.learner import handle_learner
from state import create_initial_state
from workflow import build_workflow

ROOT = Path(__file__).resolve().parent


def pending_interrupts(snapshot):
    return [i for task in snapshot.tasks for i in task.interrupts]


def dispatch(payload):
    if payload.get('actor') == 'teacher':
        return handle_teacher(payload)
    if payload.get('actor') == 'learner':
        return handle_learner(payload)
    raise ValueError('Unknown interrupt actor')


def run_session(graph, config, initial=None):
    if initial is not None:
        graph.invoke(initial, config=config)
    while True:
        snapshot = graph.get_state(config)
        pending = pending_interrupts(snapshot)
        if pending:
            if len(pending) != 1:
                raise RuntimeError('V1 expects exactly one interrupt')
            response = dispatch(pending[0].value)
            graph.invoke(Command(resume=response), config=config)
        elif snapshot.next:
            # Resume an interrupted/failed execution from its checkpoint.
            graph.invoke(None, config=config)
        else:
            print('\n===== Session Status =====')
            print('next_action:', snapshot.values.get('next_action'))
            print('session_completed:', snapshot.values.get('session_completed', False))
            return snapshot.values


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--resume', metavar='SESSION_ID')
    parser.add_argument('--learner-id', default='learner_001')
    parser.add_argument('--list', action='store_true')
    args = parser.parse_args()
    if args.list and args.resume:
        parser.error('--list and --resume are mutually exclusive')
    os.umask(0o077)
    folder = ROOT / 'checkpoints'
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / 'kedu.sqlite'
    with SqliteSaver.from_conn_string(str(path)) as saver:
        saver.setup()
        path.chmod(0o600)
        if args.list:
            seen = set()
            for checkpoint in saver.list(None):
                tid = checkpoint.config['configurable']['thread_id']
                if tid not in seen:
                    print(tid)
                    seen.add(tid)
            return
        graph = build_workflow(checkpointer=saver)
        if args.resume:
            sid = args.resume
            initial = None
        else:
            initial = create_initial_state(teacher_instruction(), learner_id=args.learner_id)
            sid = initial['session_id']
        config = {'configurable': {'thread_id': sid}, 'recursion_limit': 1000}
        if args.resume and saver.get_tuple(config) is None:
            parser.error('Session not found')
        print('Session ID:', sid, flush=True)
        print(f'Resume: python main.py --resume {sid}', flush=True)
        try:
            run_session(graph, config, initial)
        except (KeyboardInterrupt, EOFError):
            print('\nStopped. Resume using the session ID above.')


if __name__ == '__main__':
    main()
