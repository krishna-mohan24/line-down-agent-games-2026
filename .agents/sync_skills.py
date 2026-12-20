#!/usr/bin/env python3
"""Copy the skills in .agents/skills/ to .claude/skills/ (Claude Code reads only that folder).

Real copies rather than symlinks, because Windows checkouts turn symlinks into plain text files.
Edit skills only in .agents/skills/, then run:   python3 .agents/sync_skills.py      (Windows: py .agents\\sync_skills.py)
Check without changing anything:                  python3 .agents/sync_skills.py --check   (exit code 1 if out of sync)
"""
import filecmp, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, DST = os.path.join(ROOT, '.agents', 'skills'), os.path.join(ROOT, '.claude', 'skills')


def differences():
    out = []
    names = sorted(set(os.listdir(SRC)) | (set(os.listdir(DST)) if os.path.isdir(DST) else set()))
    for n in names:
        s, d = os.path.join(SRC, n), os.path.join(DST, n)
        if not os.path.isdir(s):
            continue
        if os.path.islink(d) or not os.path.isdir(d):
            out.append(n)
            continue
        cmp = filecmp.dircmp(s, d)
        stack = [cmp]
        while stack:
            c = stack.pop()
            if c.left_only or c.right_only or filecmp.cmpfiles(c.left, c.right, c.common_files, shallow=False)[1:] != ([], []):
                out.append(n)
                break
            stack.extend(c.subdirs.values())
    out += [n for n in (os.listdir(DST) if os.path.isdir(DST) else []) if not os.path.isdir(os.path.join(SRC, n))]
    return sorted(set(out))


def main():
    diff = differences()
    if '--check' in sys.argv:
        if diff:
            print('Out of sync with .agents/skills: ' + ', '.join(diff) + '. Run: python3 .agents/sync_skills.py')
            sys.exit(1)
        print('.claude/skills matches .agents/skills')
        return
    os.makedirs(DST, exist_ok=True)
    for n in diff:
        d = os.path.join(DST, n)
        if os.path.islink(d) or os.path.isfile(d):
            os.remove(d)
        elif os.path.isdir(d):
            shutil.rmtree(d)
        if os.path.isdir(os.path.join(SRC, n)):
            shutil.copytree(os.path.join(SRC, n), d)
    print('Synced: ' + (', '.join(diff) if diff else 'nothing to do'))


if __name__ == '__main__':
    main()
