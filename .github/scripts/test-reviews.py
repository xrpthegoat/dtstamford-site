#!/usr/bin/env python3
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import subprocess
import tempfile
from reviews import PAGES, SOURCE, render, validate, write_snapshot

root = Path(__file__).resolve().parents[2]
snapshot = json.loads((root / 'data/google-reviews.json').read_text())
for count, rating in [(99, 4.9), (97, 4.4)]:
    data = dict(snapshot, reviewCount=count, rating=rating, checkedAt='2025-06-17T12:00:00+00:00')
    score = f'{rating:.1f}'
    expected = {
        'index.html': (
            f'{score}★ {count} Reviews | John Restrepo</title>',
            f'aria-label="{score} stars from {count} Google reviews"',
            f'<strong>{score}</strong> · {count} Google reviews',
            f'<span class="cv">{score}</span><span class="u">★</span>',
            f'{score}-star rating across {count} Google reviews',
            f'{score}★ across {count} Google reviews',
            '<span class="stars">★★★★★</span>' if rating == 4.9 else '<span class="stars">★★★★☆</span>',
        ),
        'about.html': (
            f'rated {score} across {count} Google reviews',
            f'<strong>{score}</strong> average across <strong>{count}</strong> reviews',
            f'{score}★ across {count} Google reviews',
        ),
        'compare.html': (
            f'{score} ★ ({count} reviews)</td>',
            f'{score}-star rating across {count} Google reviews',
            f'{score}-star record across {count} Google reviews',
        ),
        'top-realtors-stamford-ct.html': (
            f'<strong>{score} stars</strong> across {count} Google reviews (verified June 17, 2025)',
        ),
        'llms-full.txt': (
            f'Rated {score} across {count} Google\nreviews (verified 2025-06-17)',
        ),
    }
    for name in PAGES:
        original = (root / name).read_text()
        result = render(name, original, data)
        for copy in expected[name]:
            assert copy in result, (name, copy)
        for match in re.finditer(r'\b(\d+)\s+Google\s+reviews\b', result):
            assert int(match[1]) == count, name
        if name == 'top-realtors-stamford-ct.html':
            zillow = [line for line in original.splitlines() if 'Zillow reviews' in line]
            assert zillow
            assert zillow == [line for line in result.splitlines() if 'Zillow reviews' in line]
        assert re.findall(r'(?:href|src)="[^"]+"', original) == re.findall(r'(?:href|src)="[^"]+"', result)
assert render('unrelated.html', '98 Google reviews', snapshot) == '98 Google reviews'
for change in [{'reviewCount': 0}, {'reviewCount': True}, {'rating': 6}, {'rating': 4.95}, {'source': 'https://example.com'}, {'checkedAt': 'bad'}]:
    try:
        validate(dict(snapshot, **change))
    except (ValueError, KeyError):
        pass
    else:
        raise AssertionError('Invalid input accepted: ' + str(change))
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp)
    subprocess.run(['git', 'init', '-q', tmp], check=True)
    (target / 'data').mkdir()
    for name in PAGES:
        (target / name).write_text((root / name).read_text())
    now = datetime.now(timezone.utc)
    write_snapshot(target, 99, 4.9, now.isoformat())
    before = (target / 'data/google-reviews.json').read_bytes()
    try:
        write_snapshot(target, 97, 5.0, (now - timedelta(days=2)).isoformat())
    except ValueError:
        pass
    else:
        raise AssertionError('Stale input accepted')
    assert (target / 'data/google-reviews.json').read_bytes() == before
    write_snapshot(target, 97, 5.0, (now + timedelta(seconds=1)).isoformat())
    assert json.loads((target / 'data/google-reviews.json').read_text())['reviewCount'] == 97
    assert (target / '.git/review-snapshot.bak').read_bytes() == before
print('Reviews passed: real-page increases/decreases, ratings and dates, preserved Zillow scores and links, invalid/stale inputs and atomic backup')
