#!/usr/bin/env python3
"""One verified Google aggregate, rendered into the site's existing review copy."""
import argparse
from datetime import datetime, timezone, timedelta
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

SOURCE = 'https://www.google.com/maps?cid=2560278430302490413'
PAGES = {'index.html', 'about.html', 'compare.html', 'top-realtors-stamford-ct.html', 'llms-full.txt'}
SCORE = r'\b[1-5]\.\d'
GOOGLE_TOTAL = r'\d+\s+Google\s+reviews\b'


def replace_once(pattern, replacement, text, label):
    result, hits = re.subn(pattern, replacement, text)
    if hits != 1:
        raise ValueError(f'Expected one {label}, found {hits}')
    return result


def validate(data):
    if data.get('source') != SOURCE:
        raise ValueError('Wrong Google business profile')
    count, rating = data.get('reviewCount'), data.get('rating')
    if type(count) is not int or not 1 <= count <= 1_000_000:
        raise ValueError('Review count must be a positive integer')
    if type(rating) not in (int, float) or not 1 <= rating <= 5 or round(rating, 1) != rating:
        raise ValueError('Rating must be between 1 and 5')
    checked = datetime.fromisoformat(data['checkedAt'].replace('Z', '+00:00'))
    if checked.tzinfo is None or checked > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError('Invalid verification timestamp')
    return data


def render(name, text, data):
    validate(data)
    if name not in PAGES:
        return text
    count, rating = str(data['reviewCount']), f"{data['rating']:.1f}"
    text, hits = re.subn(r'\b\d+(?=\s+Google\s+reviews\b)', count, text)
    if not hits:
        raise ValueError('Expected Google review copy missing: ' + name)
    # Rating copy is owned by this snapshot only when it names Google reviews
    # or matches a specific review field on one of the consuming pages.
    text, hits = re.subn(
        SCORE + r'(?=(?:★ across|[- ]star (?:rating|record) across| across| stars</strong> across)\s+'
        + GOOGLE_TOTAL + ')', rating, text)
    if not hits:
        raise ValueError('Expected Google rating copy missing: ' + name)
    if name == 'index.html':
        stars = '★' * round(data['rating']) + '☆' * (5 - round(data['rating']))
        badge = (r'(<a class="reviews-badge[^"]*"[^>]* aria-label=")' + SCORE
                 + r'( stars from ' + GOOGLE_TOTAL + r'"><span class="stars">)[★☆]+'
                 + r'(</span> <strong>)' + SCORE + r'(</strong> · ' + GOOGLE_TOTAL + r'</a>)')
        text = replace_once(badge, lambda m: m[1] + rating + m[2] + stars + m[3] + rating + m[4],
                            text, 'homepage Google review badge')
        title = SCORE + r'★ \d+(?= Reviews \| John Restrepo</title>)'
        text = replace_once(title, f'{rating}★ {count}', text, 'homepage Google review title')
        stat = (r'(<span class="cv">)' + SCORE
                + r'(</span><span class="u">★</span></div><div class="l">Star rating across '
                + GOOGLE_TOTAL + ')')
        text = replace_once(stat, lambda m: m[1] + rating + m[2], text, 'homepage Google review stat')
    if name == 'about.html':
        row = r'(<th>Google reviews</th><td><strong>)' + SCORE + (
            r'(</strong> average across <strong>)\d+(</strong> reviews</td>)')
        text = replace_once(row, lambda m: m[1] + rating + m[2] + count + m[3],
                            text, 'about-page Google review row')
    if name == 'compare.html':
        row = r'(<td[^>]*>)' + SCORE + r' ★ \(\d+\+? reviews\)(</td>)'
        text = replace_once(row, lambda m: f'{m[1]}{rating} ★ ({count} reviews){m[2]}',
                            text, 'comparison Google review cell')
    if name == 'top-realtors-stamford-ct.html':
        date = datetime.fromisoformat(data['checkedAt'].replace('Z', '+00:00'))
        text = replace_once(r'(Google reviews \(verified )[^)]+',
                            lambda m: m[1] + date.strftime('%B ') + str(date.day) + date.strftime(', %Y'),
                            text, 'directory Google review date')
    if name == 'llms-full.txt':
        date = datetime.fromisoformat(data['checkedAt'].replace('Z', '+00:00'))
        text = replace_once(r'(Google\s+reviews) \((?:as of|verified) [^)]+\)',
                            lambda m: m[1] + ' (verified ' + date.strftime('%Y-%m-%d') + ')',
                            text, 'AI guide Google review date')
    return text


def write_snapshot(root, count, rating, checked_at):
    data = validate({'reviewCount': count, 'rating': rating, 'checkedAt': checked_at, 'source': SOURCE})
    checked = datetime.fromisoformat(checked_at.replace('Z', '+00:00'))
    if datetime.now(timezone.utc) - checked > timedelta(hours=24):
        raise ValueError('A new snapshot requires a Google observation from the last 24 hours')
    path = root / 'data/google-reviews.json'
    git_dir = Path(subprocess.check_output(['git', 'rev-parse', '--absolute-git-dir'], cwd=root, text=True).strip())
    with (git_dir / 'review-snapshot.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = path.read_bytes() if path.exists() else None
        if old:
            previous = validate(json.loads(old))
            if checked < datetime.fromisoformat(previous['checkedAt'].replace('Z', '+00:00')):
                raise ValueError('Refusing an older verification')
        # Prove every consuming page can render before changing the data.
        for name in PAGES:
            render(name, (root / name).read_text(), data)
        if old:
            (git_dir / 'review-snapshot.bak').write_bytes(old)
        encoded = (json.dumps(data, indent=2) + '\n').encode()
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.reviews-')
        try:
            with os.fdopen(fd, 'wb') as file:
                file.write(encoded)
                file.flush()
                os.fsync(file.fileno())
            validate(json.loads(Path(temporary).read_bytes()))
            os.replace(temporary, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if Path(temporary).exists():
                Path(temporary).unlink()
    print(f"Verified snapshot saved: {rating:.1f}, {count} reviews, {checked_at}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, required=True)
    parser.add_argument('--rating', type=float, required=True)
    parser.add_argument('--checked-at', required=True)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    write_snapshot(args.root, args.count, args.rating, args.checked_at)
