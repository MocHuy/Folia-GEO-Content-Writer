"""Write a blank hand-scoring sheet (Markdown) from saved UC01 scenario results.

Read-only: no model call, no .env. The sheet shows the brief, the profile and the 30 final
questions, never the model's own review verdicts, so the scorer is not anchored on them.

Usage: python scripts/uc01_scoring_sheet.py <uc01-case.json> [more.json ...] --output sheet.md
"""
import argparse
import json
from pathlib import Path

INTENTS = {'informational': 'TT', 'navigational': 'ĐH', 'commercial': 'CN', 'transactional': 'GD'}


def cell(value):
    return str(value).replace('|', '\\|').replace('\n', ' ').strip()


def set_section(number, path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    final = ((data.get('dedup') or {}).get('prompt_set') or {}).get('prompts')
    if not final:
        raise SystemExit(f'{path}: không có bộ câu cuối (ca chưa đạt lọc trùng); chọn ca khác.')
    attributes = data['extraction']['profile']['attributes']
    personas = {row['id']: f'P{index}' for index, row in enumerate(attributes['personas'], 1)}
    topics = data['input']['topics']
    lines = [f'## Bộ {number}: {cell(attributes["name"])}, ca `{data["case_id"]}`', '',
             f'Nguồn: `{Path(path).parent.name}/{Path(path).name}`, model `{data.get("model")}`.', '',
             '**Brief:**', '', *[f'> {cell(line)}' for line in data['input']['brief'].strip().splitlines()], '',
             '**Chủ đề:** ' + '; '.join(f'T{index} "{cell(topic)}"' for index, topic in enumerate(topics, 1)), '',
             '**Persona:** ' + '; '.join(f'{personas[row["id"]]} {cell(row["name"])} ({cell(row.get("need") or "")})'
                                         for row in attributes['personas']), '',
             '**Đối thủ:** ' + ', '.join(cell(row['name']) for row in attributes['competitors']), '',
             '| Mã | Câu hỏi | Ý định | Chủ đề | Persona | Nhắc tên | Q1 | Q2 | Q3 | Q4 | Trùng với | Ghi chú |',
             '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for row in final:
        topic = f'T{topics.index(row["topic"]) + 1}' if row.get('topic') in topics else cell(row.get('topic'))
        lines.append(f'| {cell(row["id"])} | {cell(row["text"])} | {INTENTS.get(row["intent"], row["intent"])} | '
                     f'{topic} | {personas.get(row.get("persona"), "")} | {"Có" if row.get("mentions_brand") else "Không"}'
                     ' | | | | | | |')
    lines += ['', f'Số câu đạt cả bốn tiêu chí (bộ {number}): ___/{len(final)}', '']
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('cases', nargs='+', type=Path)
    parser.add_argument('--output', type=Path, required=True, help='File Markdown, ghi UTF-8.')
    args = parser.parse_args(argv)
    text = '\n'.join(set_section(number, path) for number, path in enumerate(args.cases, 1))
    args.output.write_text(text, encoding='utf-8')


if __name__ == '__main__':
    main()
