#!/usr/bin/env python3
"""Install one chosen set of PWC skills without replacing other skills."""
import argparse
import json
import re
import shutil
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent
NAMES = sorted(p.name for p in (SOURCE / 'skills').glob('pwc-*') if (p / 'SKILL.md').is_file())
MARKER = '.pwc-installed'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', choices=('pwc', 'short'))
    parser.add_argument('--home', type=Path, default=Path.home())
    args = parser.parse_args()
    config = args.home / '.config' / 'pwc' / 'skills.json'
    previous = json.loads(config.read_text()).get('prefix') if config.exists() else None
    choice = args.prefix or previous or 'pwc'
    roots = [args.home / '.agents' / 'skills', args.home / '.claude' / 'skills',
             args.home / '.cursor' / 'skills']
    def owned(path):
        if path.is_symlink():
            return path.resolve() in [(SOURCE / 'skills' / name).resolve() for name in NAMES]
        return path.is_dir() and (path / MARKER).is_file() and (path / MARKER).read_text().strip() == str(SOURCE)
    for root in roots:
        for name in NAMES:
            candidate = name if choice == 'pwc' else name.removeprefix('pwc-')
            path = root / candidate
            if (path.exists() or path.is_symlink()) and not owned(path):
                raise SystemExit(f'pwc: skill path belongs to another installation: {path}')
    for root in roots:
        root.mkdir(parents=True, exist_ok=True)
        for name in NAMES:
            for candidate in (name, name.removeprefix('pwc-')):
                path = root / candidate
                if owned(path):
                    if path.is_symlink():
                        path.unlink()
                    else:
                        shutil.rmtree(path)
            target = root / (name if choice == 'pwc' else name.removeprefix('pwc-'))
            shutil.copytree(SOURCE / 'skills' / name, target, symlinks=True)
            skill = target / 'SKILL.md'
            content = skill.read_text()
            if choice == 'short':
                content = re.sub(r'pwc-(?=' + '|'.join(re.escape(n.removeprefix('pwc-')) + r'\b' for n in NAMES) + ')', '', content)
            skill.write_text(content)
            (target / MARKER).write_text(str(SOURCE) + '\n')
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps({'prefix': choice}, indent=2) + '\n')
    print(choice)

if __name__ == '__main__':
    main()
