"""Validate the OS-observed group and both process exits, not a supervisor label."""


def check_group(parent,child,group,stopped,exits):
    if parent==child or parent!=group or len(stopped)!=2 or set(stopped)!={parent,child} or not all(stopped.values()):
        raise RuntimeError('original process-group stop cutpoint not established')
    assert set(exits)=={parent,child} and all(exits.values()), 'owned process survived host crash'
    return {'parent':parent,'child':child,'group':group,'stopped':stopped,'exits':exits}
