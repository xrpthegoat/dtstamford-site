#!/usr/bin/env python3
"""Exercise exact packaging, scoped conversion coverage and failure gates."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile

spec = importlib.util.spec_from_file_location('package_site', Path(__file__).with_name('package-site.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

css = '.example { color: gold; }\n' * 80
source = ('<!doctype html><style>' + css + '</style>'
          '<script>const literal = "<style>not CSS</style>";</script>'
          '<style id="dynamic">' + css + '</style>'
          '<style>' + css + '.image{background:url(../photo.jpg)}</style>'
          '<p>A <b>spaced</b> sentence.</p>')
with tempfile.TemporaryDirectory() as tmp:
    root, out = Path(tmp) / 'source', Path(tmp) / 'output'
    root.mkdir()
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    for i in range(5):
        (root / f'{i}.html').write_text(source)
    subprocess.run(['git', 'add', '.'], cwd=root, check=True)
    module.package(root, out)
    shared = list((out / 'assets/shared-css').glob('*.css'))
    assert len(shared) == 1 and shared[0].read_text() == css
    rendered = (out / '0.html').read_text()
    link = '<link rel="stylesheet" href="/assets/shared-css/' + shared[0].name + '">'
    assert rendered.replace(link, '<style>' + css + '</style>', 1) == source
    assert len(module.Styles(source).blocks) == 1
    try:
        module.package(root, out)
    except ValueError:
        pass
    else:
        raise AssertionError('Existing output was not rejected')
    # Sparse file proves the budget check without allocating a gigabyte.
    with (root / 'oversize.bin').open('wb') as file:
        file.truncate(951_000_000)
    subprocess.run(['git', 'add', 'oversize.bin'], cwd=root, check=True)
    # Test just the actual final budget by a small injected stat total would
    # bypass copying; instead exercise the real oversized artifact end to end.
    try:
        module.package(root, Path(tmp) / 'too-big')
    except AssertionError as error:
        assert 'safety budget' in str(error)
    else:
        raise AssertionError('Oversized publication was not rejected')

conversion_markup = (
    '<link rel="stylesheet" href="/assets/conversion-tracking.css?v=20261214">\n'
    '<script src="/assets/conversion-tracking.js?v=20261214" defer></script>\n'
)


def tracked_fixture(root, pages, assets=True):
    root.mkdir()
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    for name, text in pages.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    if assets:
        for name in ('assets/conversion-tracking.js', 'assets/conversion-tracking.css'):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('/* fixture asset */')
    subprocess.run(['git', 'add', '.'], cwd=root, check=True)


def page(body):
    return ('<!doctype html><html><head><title>Fixture</title><style>' + css
            + '</style><script>const literal = "</head>";</script></head><body>'
            + body + '</body></html>')


with tempfile.TemporaryDirectory() as tmp:
    root, out = Path(tmp) / 'source', Path(tmp) / 'output'
    pages = {
        'contact.html': page('<a href="tel:2038833399">Call</a>'),
        'homes/fixture.html': page('<a href="sms:+12038833399?&amp;body=Fixture">Text</a>'),
        'homes/implicit-head.html': ('<!doctype html><html><head><title>IDX fixture</title>'
                                     '<style>' + css + '</style>'
                                     '<script type="application/ld+json">{"name":"Fixture"}</script>'
                                     '<link rel="stylesheet" href="/assets/studio-site.css"><body id="top">'
                                     '<a href="sms:+12038833399?&amp;body=Fixture">Text</a></body></html>'),
        'showing.html': page('<a data-conversion="showing" href="mailto:john@example.test">Tour</a>'),
        'search.html': page('<div id="drawerBody"></div>'),
        'privacy-policy.html': page('<h1>Privacy</h1>'),
        'thanks.html': page('<h1>Thank you</h1>'),
        'unrelated.html': page('<a href="tel:2025550111">Other business</a>'),
        'literal.html': page('<!-- <a href="tel:2038833399">Comment</a> -->'
                             '<script>const literal = \'<a href="sms:2038833399">\';</script>'),
    }
    tracked_fixture(root, pages)
    module.package(root, out)
    styles = list((out / 'assets/shared-css').glob('*.css'))
    assert len(styles) == 1 and styles[0].read_text() == css
    style_link = '<link rel="stylesheet" href="/assets/shared-css/' + styles[0].name + '">'
    expected = {'contact.html', 'homes/fixture.html', 'homes/implicit-head.html',
                'showing.html', 'search.html', 'privacy-policy.html'}
    for name, original in pages.items():
        rendered = (out / name).read_text()
        assert (conversion_markup in rendered) == (name in expected), name
        expanded = rendered.replace(conversion_markup, '', 1).replace(style_link, '<style>' + css + '</style>', 1)
        assert expanded == original, 'Other markup changed: ' + name
        if name in expected:
            assert rendered.index(conversion_markup) > rendered.index('</script>')
            assert module.include_conversions(name, rendered) == rendered
    for name in module.CONVERSION_FILES:
        assert (out / name).read_bytes() == (root / name).read_bytes()

    # Existing source references keep their spelling and attributes without duplicates.
    already = page('<a href="tel:+1 (203) 883-3399">Call</a>').replace(
        '</script></head>', '</script><link media="all" rel="stylesheet" href="../assets/conversion-tracking.css?v=20261214">'
        '<script defer src="../assets/conversion-tracking.js?v=20261214"></script></head>')
    assert module.include_conversions('nested/already.html', already) == already
    try:
        module.include_conversions('nested/outdated.html', already.replace('v=20261214', 'v=old'))
    except ValueError as error:
        assert 'version' in str(error)
    else:
        raise AssertionError('Outdated conversion references could execute twice')

# Retain the exact production failure as a consumer check while that generated
# listing exists. The permanent implicit-head fixture above survives its expiry.
example = Path(__file__).resolve().parents[2] / 'homes/0-june-road-stamford-connecticut-24169936.html'
if example.is_file():
    original = example.read_text()
    rendered = module.include_conversions(example.name, original)
    assert conversion_markup in rendered
    assert rendered.replace(conversion_markup, '', 1) == original
    assert rendered.index(conversion_markup) < rendered.index('<body')

with tempfile.TemporaryDirectory() as tmp:
    root, out = Path(tmp) / 'source', Path(tmp) / 'output'
    tracked_fixture(root, {'contact.html': page('<a href="tel:2038833399">Call</a>')}, assets=False)
    try:
        module.package(root, out)
    except ValueError as error:
        assert 'both tracked conversion assets' in str(error)
        assert not out.exists()
    else:
        raise AssertionError('Contact markup was published without its tracked conversion assets')

try:
    module.include_conversions('fragment.html', '<a href="tel:2038833399">Call</a>')
except ValueError as error:
    assert 'closing head' in str(error)
else:
    raise AssertionError('Conversion references were inserted outside a real head')

print('Package tests passed: exact round trip, CSS exclusions, size/output guards, '
      'contact/search/privacy coverage, literal exclusions, conversion idempotence and missing assets')
