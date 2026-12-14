"""Every reusable skill keeps the contract sections the course brief asks for, and carries no script."""
import re

import pytest

from backend.paths import ROOT

SKILLS = sorted(path.parent for path in (ROOT / 'backend/assets/skills').glob('*/SKILL.md'))
SECTIONS = ['Khi dùng', 'Đầu vào', 'Đầu ra', 'Các bước', 'Ràng buộc', 'Ví dụ', 'Final check']


@pytest.mark.parametrize('folder', SKILLS, ids=lambda folder: folder.name)
def test_skill_contract_is_complete(folder):
    text = (folder / 'SKILL.md').read_text(encoding='utf-8')
    assert re.match(rf'---\nname: {folder.name}\ndescription: \S.+\n---\n', text)
    parts = dict(re.findall(r'^## (.+)\n+([\s\S]*?)(?=^## |\Z)', text, re.M))
    assert all(parts.get(name, '').strip() for name in SECTIONS)
    assert [path.name for path in folder.rglob('*') if path.is_file()] == ['SKILL.md']


def test_visibility_report_names_the_five_measured_metrics():
    from backend.domains.brand.visibility import METRICS
    text = (ROOT / 'backend/assets/skills/visibility-report/SKILL.md').read_text(encoding='utf-8')
    assert all(f'`{name}`' in text for name in METRICS)
