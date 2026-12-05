import pytest
from services import editor_images


def test_local_names_and_duplicate_files():
    text = '[[File:cat_one.jpg|thumb]] [[ಚಿತ್ರ:Cat one.jpg]] [[Image:Dog.jpg]] <!-- [[File:no.jpg]] --> [[:File:link.jpg]]'
    assert editor_images.files_in_wikitext(text, ['File', 'Image', 'ಚಿತ್ರ']) == {'Cat one.jpg', 'Dog.jpg'}


def test_contributor_images_are_new_and_still_present(monkeypatch):
    monkeypatch.setattr('services.editor_prose_delta.fetch_revision_history', lambda *a, **kw: [
        {'revid': 2, 'parentid': 1, 'user': 'Alice', 'timestamp': '2026-01-01T12:00:00Z'},
        {'revid': 4, 'parentid': 3, 'user': 'Alice', 'timestamp': '2026-01-02T12:00:00Z'},
    ])
    monkeypatch.setattr('services.editor_prose_counter.fetch_namespace_names', lambda _: ((), ('File',)))
    monkeypatch.setattr('services.editor_images.existing_images', lambda base, files: files)
    monkeypatch.setattr('services.editor_prose_counter.fetch_wikitext_batch', lambda *a: {
        1: '[[File:Old.jpg]]', 2: '[[File:Old.jpg]] [[File:New.jpg]]',
        3: '[[File:Old.jpg]] [[File:New.jpg]] [[File:Other.jpg]]',
        4: '[[File:Old.jpg]] [[File:New.jpg]] [[File:Other.jpg]] [[File:Two.jpg]]',
    })
    assert editor_images.count_added('https://en.wikipedia.org/wiki/X', None, None, 'Alice', 4) == 2


def test_gallery_and_infobox_images():
    text = '{{Infobox|image=Example.jpg|caption=Not an image.jpg}}\n<gallery>\nFile:Other.png|caption\nಚಿತ್ರ:Third.svg\nBare.jpg|caption\n</gallery>'
    assert editor_images.files_in_wikitext(text, ['File', 'ಚಿತ್ರ']) == {'Example.jpg', 'Other.png', 'Third.svg', 'Bare.jpg'}


def test_removed_and_readded_by_another_editor_is_not_credited(monkeypatch):
    revisions = [
        {'revid': 2, 'parentid': 1, 'user': 'Alice', 'timestamp': '2026-01-01T12:00:00Z'},
        {'revid': 3, 'parentid': 2, 'user': 'Bob', 'timestamp': '2026-01-02T12:00:00Z'},
        {'revid': 4, 'parentid': 3, 'user': 'Bob', 'timestamp': '2026-01-03T12:00:00Z'},
    ]
    monkeypatch.setattr('services.editor_prose_delta.fetch_revision_history', lambda *a, **kw: revisions)
    monkeypatch.setattr('services.editor_prose_counter.fetch_namespace_names', lambda _: ((), ('File',)))
    monkeypatch.setattr('services.editor_prose_counter.fetch_wikitext_batch', lambda *a: {1: '', 2: '[[File:New.jpg]]', 3: '', 4: '[[File:New.jpg]]'})
    monkeypatch.setattr('services.editor_images.existing_images', lambda base, files: files)
    assert editor_images.count_added('https://en.wikipedia.org/wiki/X', None, None, 'Alice', 4) == 0


def test_missing_files_are_not_counted(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {'query': {'pages': [{'missing': True}]}}
    monkeypatch.setattr('services.editor_images.requests.get', lambda *a, **kw: Response())
    assert editor_images.existing_images('https://en.wikipedia.org', {'Missing.jpg'}) == set()


def test_no_edits_and_missing_content(monkeypatch):
    monkeypatch.setattr('services.editor_prose_delta.fetch_revision_history', lambda *a, **kw: [])
    assert editor_images.count_added('https://en.wikipedia.org/wiki/X', None, None, 'Alice', 4) == 0
    monkeypatch.setattr('services.editor_prose_delta.fetch_revision_history', lambda *a, **kw: [{'revid': 4, 'parentid': 3, 'user': 'Alice'}])
    monkeypatch.setattr('services.editor_prose_counter.fetch_namespace_names', lambda _: ((), ('File',)))
    monkeypatch.setattr('services.editor_prose_counter.fetch_wikitext_batch', lambda *a: {4: ''})
    with pytest.raises(ValueError, match='Could not determine'):
        editor_images.count_added('https://en.wikipedia.org/wiki/X', None, None, 'Alice', 4)
