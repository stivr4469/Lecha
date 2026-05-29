#!/usr/bin/env python3
"""
Скрипт для сбора Python и Wiki файлов проекта в один текстовый файл.
Исключает: бэкап-файлы, документацию, конфиги.
"""

import os
from pathlib import Path
from datetime import datetime

# Папки, которые НЕ включать в экспорт
EXCLUDED_DIRS = {'__pycache__', '.git', '.qwen', 'node_modules', '.pytest_cache'}

# Файлы, которые ИСКЛЮЧАТЬ по имени
EXCLUDED_NAME_PATTERNS = ['backup', '_backup']


def should_include_file(file_path: Path, base_path: Path) -> bool:
    """Проверяет, нужно ли включать файл."""
    rel = file_path.relative_to(base_path)
    rel_lower = str(rel).lower()

    # Исключаем бэкапы
    for pat in EXCLUDED_NAME_PATTERNS:
        if pat in rel_lower:
            return False

    return True


def should_include_dir(dir_path: Path) -> bool:
    """Проверяет, нужно ли заходить в директорию."""
    return dir_path.name not in EXCLUDED_DIRS


def collect_files(base_path: Path) -> list:
    """Собирает .py и .md (только Wiki) файлы."""
    files_to_include = []

    # 0) Ключевые файлы корня (README, .env.example)
    root_files = ["README.md", ".env.example"]
    for rf in root_files:
        fp = base_path / rf
        if fp.exists():
            files_to_include.append(fp)

    # 1) Python файлы из src/
    src_path = base_path / "src"
    if src_path.exists():
        for root, dirs, files in os.walk(src_path):
            root_path = Path(root)
            dirs[:] = [d for d in dirs if should_include_dir(Path(d))]
            for file in files:
                if file.endswith('.py'):
                    full_path = root_path / file
                    if should_include_file(full_path, base_path):
                        files_to_include.append(full_path)

    # 2) Wiki .md файлы из brain/
    wiki_sections = ["brain/users", "brain/topics"]
    for section in wiki_sections:
        section_path = base_path / section
        if section_path.exists():
            for root, dirs, files in os.walk(section_path):
                root_path = Path(root)
                dirs[:] = [d for d in dirs if should_include_dir(Path(d))]
                for file in files:
                    if file.endswith('.md'):
                        full_path = root_path / file
                        files_to_include.append(full_path)

    # 3) Навыки и хуки (skills/, hooks/) — тоже Wiki
    for extra_dir in ["skills", "hooks"]:
        extra_path = base_path / extra_dir
        if extra_path.exists():
            for root, dirs, files in os.walk(extra_path):
                root_path = Path(root)
                dirs[:] = [d for d in dirs if should_include_dir(Path(d))]
                for file in files:
                    if file.endswith('.md'):
                        full_path = root_path / file
                        files_to_include.append(full_path)

    # Сортируем
    files_to_include.sort()
    return files_to_include


def write_export(files: list, base_path: Path, output_file: Path):
    """Записывает экспортный файл."""
    py_count = sum(1 for f in files if f.suffix == '.py')
    md_count = sum(1 for f in files if f.suffix == '.md')

    print(f"📋 Итого файлов: {len(files)}")
    print(f"  🐍 Python (.py): {py_count}")
    print(f"  📝 Wiki (.md):   {md_count}")

    # Проверяем Wiki-наличие
    wiki_expected = ["brain/users", "brain/topics"]
    for we in wiki_expected:
        wp = base_path / we
        if wp.exists():
            actual = [f for f in files if we in str(f)]
            print(f"  ✅ {we}: {len(actual)} файлов")
        else:
            print(f"  ❌ {we}: не найдена")

    with open(output_file, 'w', encoding='utf-8') as out:
        out.write("=" * 80 + "\n")
        out.write("SOCIAL PERSONA AGENT - PYTHON + WIKI SOURCE CODE\n")
        out.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        out.write(f"Total files: {len(files)} (Python: {py_count}, Wiki: {md_count})\n")
        out.write("=" * 80 + "\n\n")

        for file_path in files:
            rel_path = file_path.relative_to(base_path)
            out.write("\n" + "=" * 80 + "\n")
            out.write(f"FILE: {rel_path}\n")
            out.write("=" * 80 + "\n\n")

            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    out.write(content)
                    if not content.endswith('\n'):
                        out.write('\n')
            except Exception as e:
                out.write(f"[ERROR reading file: {e}]\n")

            out.write("\n")

    print(f"\n📄 Результат: {output_file}")


if __name__ == "__main__":
    base = Path(__file__).parent
    output = base / "PROJECT_EXPORT.txt"

    print("🔍 Сбор Python + Wiki файлов проекта...")
    files = collect_files(base)
    write_export(files, base, output)
    print("✅ Готово!")
