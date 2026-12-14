"""Validate the OS-observed group and all synthetic member exits, not a supervisor label."""


def check_group(parent,child,group,stopped,exits,*,witness=None):
    members={parent,child} if witness is None else {parent,child,witness}
    if parent==child or parent!=group or (witness is not None and len(members)!=3) or set(stopped)!=members or not all(stopped.values()):
        raise RuntimeError('original process-group stop cutpoint not established')
    assert set(exits)==members and all(exits.values()), 'owned process survived host crash'
    return {'parent':parent,'child':child,'group':group,'stopped':stopped,'exits':exits, 'witness':witness}
