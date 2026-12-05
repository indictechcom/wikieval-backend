import re
import mwparserfromhell
import requests
from services import editor_prose_counter, editor_prose_delta


def _filename(value, names, require_prefix=False):
    value = value.strip()
    prefix, sep, rest = value.partition(':')
    if sep and prefix.strip().replace('_', ' ').casefold() in names:
        value = rest
    elif require_prefix or sep:
        return None
    value = re.sub(r'[ _]+', ' ', value.strip())
    if not value or any(char in value for char in '[]{}<>|'):
        return None
    return value[0].upper() + value[1:]


def files_in_wikitext(wikitext, namespace_names):
    names = {name.replace('_', ' ').casefold() for name in namespace_names}
    code = mwparserfromhell.parse(wikitext)
    files = set()
    for link in code.filter_wikilinks():
        filename = _filename(str(link.title), names, require_prefix=True)
        if filename:
            files.add(filename)
    for tag in code.filter_tags():
        if str(tag.tag).strip().casefold() == 'gallery' and tag.contents:
            for line in str(tag.contents).splitlines():
                filename = _filename(line.split('|', 1)[0], names)
                if filename:
                    files.add(filename)
    for template in code.filter_templates():
        for param in template.params:
            key = str(param.name).strip().casefold().replace(' ', '_')
            if not re.fullmatch(r'(?:image|image_file|image_name|photo|picture|logo)\d*', key):
                continue
            filename = _filename(str(param.value), names)
            if filename:
                files.add(filename)
    return files


def existing_images(base_url, filenames):
    """vallidates the file existence and media type using the source wiki/Commons."""
    if not filenames:
        return set()
    valid = set()
    for filename in sorted(filenames):
        response = requests.get(
            f'{base_url}/w/api.php',
            params={'action': 'query', 'format': 'json', 'formatversion': '2',
                    'prop': 'imageinfo', 'iiprop': 'mime', 'redirects': '1',
                    'titles': 'File:' + filename},
            headers={'User-Agent': editor_prose_counter.USER_AGENT},
            timeout=editor_prose_counter.HTTP_TIMEOUT)
        response.raise_for_status()
        data = response.json()
        if 'error' in data or not data.get('query', {}).get('pages'):
            raise ValueError('Could not verify image files')
        page = data['query']['pages'][0]
        info = page.get('imageinfo') or []
        if info and info[0].get('mime', '').startswith('image/'):
            valid.add(filename)
    return valid


def count_added(article_link, start, end, user, revision_id):
    if not user or not revision_id:
        raise ValueError('Submitter and revision are required to count images')
    base_url, title = editor_prose_counter.title_from_link(article_link)
    revisions = editor_prose_delta.fetch_revision_history(base_url, title, start=start)
    revisions = [r for r in revisions if r['revid'] <= revision_id]
    if not revisions:
        return 0
    scoped_ids = {r['revid'] for r in editor_prose_delta.select_scope(revisions, start, end, user)}
    if not scoped_ids:
        return 0
    _, names = editor_prose_counter.fetch_namespace_names(base_url)
    needed = editor_prose_delta.revids_to_measure(revisions) | {revision_id}
    contents = editor_prose_counter.fetch_wikitext_batch(base_url, sorted(needed))
    if not needed.issubset(contents):
        raise ValueError('Could not determine the images added; please try again')
    files = {rid: files_in_wikitext(contents[rid], names) for rid in needed}
    base = files[revisions[0]['parentid']] if revisions[0].get('parentid') else set()
    credited = set()
    for revision in revisions:
        parent = revision.get('parentid')
        before = files[parent] if parent else set()
        after = files[revision['revid']]
        credited -= before - after
        if revision['revid'] in scoped_ids:
            credited |= (after - before) - base
    return len(existing_images(base_url, credited & files[revision_id]))
