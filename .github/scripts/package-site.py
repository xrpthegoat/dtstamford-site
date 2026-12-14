#!/usr/bin/env python3
"""Package tracked public files, share CSS and wire contact conversion assets.

Source HTML stays unchanged. Each replacement can be expanded byte-for-byte to
the source; conversion references are the only added markup. The complete
published file set is retained. No HTML minifier.
"""
import collections
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import unquote, urljoin, urlsplit
from reviews import PAGES as REVIEW_PAGES, render as render_reviews, validate as validate_reviews


CONVERSION_VERSION = '20261214'
CONVERSION_FILES = {'assets/conversion-tracking.css', 'assets/conversion-tracking.js'}
CONVERSION_PAGES = {'search.html', 'privacy-policy.html'}
BUSINESS_NUMBERS = {'2038833399', '12038833399'}


class Styles(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=False)
        self.text = text
        self.lines = [0]
        for match in re.finditer('\n', text):
            self.lines.append(match.end())
        self.current = None
        self.blocks = []
        self.contact_controls = False
        self.head_close = None
        self.body_start = None
        self.asset_references = []
        self.feed(text)

    def absolute_offset(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == 'body' and self.body_start is None:
            self.body_start = self.absolute_offset()
        if tag == 'a' and attributes.get('href'):
            href = attributes['href'].strip()
            if attributes.get('data-conversion') == 'showing':
                self.contact_controls = True
            if href.lower().startswith(('tel:', 'sms:')):
                parsed = urlsplit(href)
                recipient = unquote(parsed.path or parsed.netloc).split(';', 1)[0]
                if re.sub(r'\D', '', recipient) in BUSINESS_NUMBERS:
                    self.contact_controls = True
        if tag == 'script' and attributes.get('src'):
            self.asset_references.append(attributes['src'])
        if tag == 'link' and 'stylesheet' in (attributes.get('rel') or '').lower().split():
            self.asset_references.append(attributes.get('href', ''))
        # Only plain styles: attributes such as id, nonce and media retain their semantics.
        if tag == 'style' and not attrs:
            start = self.absolute_offset()
            self.current = (start, start + len(self.get_starttag_text()))

    def handle_endtag(self, tag):
        if tag == 'head':
            self.head_close = self.absolute_offset()
        if tag == 'style' and self.current:
            start, content_start = self.current
            end = self.absolute_offset()
            close = self.text.index('>', end) + 1
            css = self.text[content_start:end]
            if len(css) >= 1024 and not re.search(r'url\s*\(|@import', css, re.I):
                self.blocks.append((start, close, css))
            self.current = None


def include_conversions(name, text):
    page = Styles(text)
    # IDX pages legally omit </head>; <body> closes the head implicitly.
    position = page.head_close if page.head_close is not None else page.body_start
    if position is None:
        raise ValueError('Contact page has no closing head or body boundary: ' + name)
    existing = collections.Counter()
    for reference in page.asset_references:
        parsed = urlsplit(urljoin('/' + name, reference))
        path = parsed.path.lstrip('/')
        if not parsed.scheme and not parsed.netloc and path in CONVERSION_FILES:
            if parsed.query != 'v=' + CONVERSION_VERSION:
                raise ValueError('Unexpected conversion asset version: ' + name)
            existing[path] += 1
    if any(count > 1 for count in existing.values()):
        raise ValueError('Duplicate conversion asset reference: ' + name)
    additions = []
    if not existing['assets/conversion-tracking.css']:
        additions.append('<link rel="stylesheet" href="/assets/conversion-tracking.css?v='
                         + CONVERSION_VERSION + '">')
    if not existing['assets/conversion-tracking.js']:
        additions.append('<script src="/assets/conversion-tracking.js?v='
                         + CONVERSION_VERSION + '" defer></script>')
    if not additions:
        return text
    markup = '\n'.join(additions) + '\n'
    packaged = text[:position] + markup + text[position:]
    if packaged[:position] + packaged[position + len(markup):] != text:
        raise AssertionError('Non-conversion markup changed: ' + name)
    return packaged


def package(root, output):
    root, output = root.resolve(), output.resolve()
    if output == root or root in output.parents:
        raise ValueError('Output must be outside the source tree')
    if output.exists():
        raise ValueError('Use a fresh output directory')
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0')
    names = [n for n in names if n and not n.startswith('.github/')
             and n not in ('.gitignore', 'AGENTS.md', 'CLAUDE.md')]
    review_data = None
    if REVIEW_PAGES.intersection(names):
        review_data = validate_reviews(json.loads((root / 'data/google-reviews.json').read_text()))
    blocks, counts, pages = {}, collections.Counter(), {}
    conversion_pages = set()
    for name in names:
        path = root / name
        if path.is_symlink():
            raise ValueError('Symlink in publication: ' + name)
        if name.endswith('.html'):
            text = path.read_text()
            pages[name] = text
            parsed = Styles(text)
            blocks[name] = parsed.blocks
            counts.update(css for _, _, css in blocks[name])
            if parsed.contact_controls or name in CONVERSION_PAGES:
                conversion_pages.add(name)
    if conversion_pages and not CONVERSION_FILES.issubset(names):
        raise ValueError('Contact pages require both tracked conversion assets')
    shared = {css: 'assets/shared-css/' + hashlib.sha256(css.encode()).hexdigest() + '.css'
              for css, count in counts.items() if count >= 5}
    output.mkdir(parents=True)
    for css, name in shared.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(css)
    changed = 0
    for name in names:
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if name not in pages:
            if name in REVIEW_PAGES:
                target.write_text(render_reviews(name, (root / name).read_text(), review_data))
            else:
                shutil.copyfile(root / name, target)
            continue
        original = text = pages[name]
        replacements = []
        for start, end, css in reversed(blocks[name]):
            if css in shared:
                link = '<link rel="stylesheet" href="/' + shared[css] + '">'
                replacements.append((link, original[start:end]))
                text = text[:start] + link + text[end:]
        restored = text
        for link, original_style in reversed(replacements):
            restored = restored.replace(link, original_style, 1)
        if restored != original:
            raise AssertionError('Non-style content changed: ' + name)
        changed += text != original
        if name in REVIEW_PAGES:
            text = render_reviews(name, text, review_data)
        if name in conversion_pages:
            text = include_conversions(name, text)
        target.write_text(text)
    total = sum(p.stat().st_size for p in output.rglob('*') if p.is_file())
    if total > 950_000_000:
        raise AssertionError(f'Published site {total:,} bytes exceeds 950 MB safety budget')
    print(json.dumps({'files': len(names), 'pagesWithSharedCSS': changed,
                      'sharedStyles': len(shared), 'pagesWithConversions': len(conversion_pages),
                      'publishedBytes': total}))


if __name__ == '__main__':
    package(Path(sys.argv[1]), Path(sys.argv[2]))
