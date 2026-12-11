"""Record unseen-case tests for a skill and report whether each workflow is proven.

Standard library only. This checks the record's consistency. It cannot tell
whether a case was truly unseen or whether a reported result is honest.
"""
import argparse
import hashlib
import json
from pathlib import Path

from bundle import local_path


RECORD = 'references/unseen-cases.json'
KINDS = ('should-pass', 'should-fail')
ROLES = ('unseen', 'regression')
RESULTS = ('pending', 'pass', 'fail', 'blocked')


def load(root):
    path = local_path(root, RECORD)
    if not path.is_file():
        return None
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.get('format_version') != 1 or not isinstance(data.get('workflows'), dict):
        raise ValueError('Expected format_version 1 and a workflows object in ' + RECORD)
    for name, flow in data['workflows'].items():
        check_workflow(root, name, flow)
    return data


def check_workflow(root, name, flow):
    if not isinstance(flow, dict) or not text(flow.get('captured_from')):
        raise ValueError(name + ': captured_from is required')
    files = flow.get('files')
    if not isinstance(files, list) or not files:
        raise ValueError(name + ': list the skill files this workflow depends on')
    for relative in files:
        if not isinstance(relative, str) or relative == RECORD or not local_path(root, relative).is_file():
            raise ValueError(name + ': not a usable skill file: ' + str(relative))
    cases = flow.get('cases')
    if not isinstance(cases, dict):
        raise ValueError(name + ': cases must be an object')
    for key, case in cases.items():
        label = name + '/' + key
        if not isinstance(case, dict):
            raise ValueError(label + ': case must be an object')
        if case.get('kind') not in KINDS or case.get('role') not in ROLES or case.get('result') not in RESULTS:
            raise ValueError(label + ': invalid kind, role or result')
        for field in ('origin', 'input', 'expected'):
            if not text(case.get(field)):
                raise ValueError(label + ': ' + field + ' is required')
        for field in ('used_while_writing', 'synthetic'):
            if not isinstance(case.get(field), bool):
                raise ValueError(label + ': ' + field + ' must be true or false')
        if case['result'] != 'pending' and not text(case.get('observed')):
            raise ValueError(label + ': a result needs an observed outcome')


def text(value):
    return isinstance(value, str) and bool(value.strip())


def fingerprint(root, files):
    digest = hashlib.sha256()
    for relative in sorted(set(files)):
        content = local_path(root, relative).read_bytes()
        digest.update((relative + '\0' + hashlib.sha256(content).hexdigest() + '\n').encode())
    return digest.hexdigest()


def counts_as_proof(flow, case):
    return (case['role'] == 'unseen' and not case['used_while_writing'] and not case['synthetic']
            and case['origin'].strip().casefold() != flow['captured_from'].strip().casefold()
            and case.get('fresh_session') is True)


def workflow_status(root, flow):
    current = fingerprint(root, flow['files'])
    reasons, proof, failed = [], set(), False
    for key, case in flow['cases'].items():
        result = case['result']
        stale = result == 'pass' and case.get('fingerprint') != current
        if result == 'fail':
            failed = True
            reasons.append(key + ': did not give the expected outcome')
        elif stale:
            reasons.append(key + ': the skill files changed after this test; rerun it')
        elif case['role'] == 'regression' and result != 'pass':
            reasons.append(key + ': regression case is ' + result)
        elif result == 'pass' and counts_as_proof(flow, case):
            proof.add(case['kind'])
    for kind in KINDS:
        if kind not in proof:
            reasons.append('no current unseen ' + kind + ' case from another source')
    status = 'failing' if failed else 'provisional' if reasons else 'proven'
    return {'status': status, 'reasons': reasons}


def skill_status(root):
    root = Path(root).resolve()
    if not (root / 'SKILL.md').is_file():
        raise ValueError('Skill entrypoint not found')
    data = load(root)
    if data is None or not data['workflows']:
        return {'proven': False, 'workflows': {}, 'note': 'No unseen-case record; treat the skill as provisional'}
    flows = {name: workflow_status(root, flow) for name, flow in data['workflows'].items()}
    return {'proven': all(f['status'] == 'proven' for f in flows.values()), 'workflows': flows}


def record(root, workflow, key, result, observed, fresh_session):
    root = Path(root).resolve()
    if result not in RESULTS[1:] or not text(observed):
        raise ValueError('Give a result of pass, fail or blocked and what was observed')
    data = load(root)
    try:
        flow = data['workflows'][workflow]
        case = flow['cases'][key]
    except (KeyError, TypeError):
        raise ValueError('Unknown workflow or case: ' + workflow + '/' + key) from None
    # A case that failed has informed the fix, so it can no longer count as unseen.
    if case['result'] == 'fail':
        case['role'] = 'regression'
    case.update(result=result, observed=observed, fresh_session=fresh_session,
                fingerprint=fingerprint(root, flow['files']))
    local_path(root, RECORD).write_text(json.dumps(data, indent=2) + '\n')
    return {'recorded': workflow + '/' + key, 'role': case['role'], **workflow_status(root, flow)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    show = commands.add_parser('status', help='report proven, provisional or failing')
    show.add_argument('skill', type=Path)
    show.add_argument('--require-proven', action='store_true', help='exit 1 unless every recorded workflow is proven')
    save = commands.add_parser('record', help='save one test result')
    save.add_argument('skill', type=Path)
    save.add_argument('workflow')
    save.add_argument('case')
    save.add_argument('--result', choices=RESULTS[1:], required=True, help='pass means the expected outcome occurred')
    save.add_argument('--observed', required=True)
    save.add_argument('--fresh-session', action='store_true', help='tester had only the skill and the case')
    args = parser.parse_args()
    try:
        if args.command == 'status':
            result = skill_status(args.skill)
            print(json.dumps(result, indent=2))
            return 1 if args.require_proven and not result['proven'] else 0
        print(json.dumps(record(args.skill, args.workflow, args.case, args.result, args.observed,
                                args.fresh_session), indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({'proven': False, 'error': str(exc)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
