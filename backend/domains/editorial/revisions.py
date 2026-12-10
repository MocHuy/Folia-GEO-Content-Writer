"""Completed drafts shown to readers, separate from immutable workflow snapshots."""


def has_complete_body(article):
    sections = article.get('content') or []
    if not sections:
        return False

    def has_text(section):
        values = [*section.get('paragraphs', []), *section.get('list', [])]
        values.extend(cell for row in section.get('table', []) for cell in row)
        return any(isinstance(value, str) and value.strip() for value in values)

    if not all(has_text(section) for section in sections):
        return False
    outline = article.get('outline') or {}
    by_id = {section.get('id'): section for section in sections if section.get('id')}
    if any(plan.get('id') not in by_id for plan in outline.get('sections', [])):
        return False
    return all(f'faq-{index + 1}' in by_id for index, _ in enumerate(outline.get('faq', [])))


def is_completed_draft(article):
    if not has_complete_body(article):
        return False
    if article.get('legacyImported'):
        return True
    return (article.get('status') in {'review', 'approved', 'published', 'rejected'}
            and article.get('stageIndex', 3) >= 3)


def completed_revisions(revisions, completions):
    completed_ids = {record['revisionId'] for record in completions}
    snapshots = {}
    for revision in revisions:
        if revision['revisionId'] not in completed_ids or not has_complete_body(revision):
            continue
        key = (revision.get('contentVersion', 0), revision['contentHash'])
        snapshots[key] = revision
    return [{**revision, 'versionNumber': index + 1}
            for index, revision in enumerate(snapshots.values())]
