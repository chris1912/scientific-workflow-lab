#!/usr/bin/env python3
"""领域构建共享的科研记录与派生工具；Codex，2026-12-03 本地适配。"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import quote, unquote

from literature_identity import group_rows


def error(code: str) -> NoReturn:
    """稳定类别不泄露私密正文。"""
    raise ValueError(code)


def safe(root: Path, relative: str, exists: bool = False) -> Path:
    """在已存在运行根内解析路径，拒绝绝对/穿越/符号链接/设备路径。"""
    root = root.resolve(strict=True)
    if not isinstance(relative, str) or not relative or ':' in relative or '\\' in relative or '\x00' in relative:
        error('UNSAFE_PATH')
    parts = relative.split('/')
    if any(not part or part in {'.', '..'} or part.endswith((' ', '.')) for part in parts):
        error('UNSAFE_PATH')
    cursor = root
    for part in parts:
        if part.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *('COM' + str(i) for i in range(1, 10)), *('LPT' + str(i) for i in range(1, 10))}:
            error('UNSAFE_PATH')
        cursor = cursor / part
        if cursor.is_symlink() or (hasattr(cursor, 'is_junction') and cursor.is_junction()):
            error('UNSAFE_PATH')
    target = cursor.resolve(strict=exists)
    if not target.is_relative_to(root) or target == root:
        error('UNSAFE_PATH')
    return target


def read_json(root: Path, name: str) -> Any:
    """只读真实UTF-8结构文件。"""
    return json.loads(safe(root, name, True).read_text(encoding='utf-8'))


def write_json(root: Path, name: str, value: Any) -> Path:
    """只创建新结果，拒绝覆盖。"""
    target = safe(root, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')
    return target


def probe() -> dict[str, Any]:
    """探测模块/命令，不联网、不读取凭据、不证明工具已执行。"""
    return {'status': 'DETECTED_ONLY', 'python_supported': sys.version_info >= (3, 10),
            'modules': {name: importlib.util.find_spec(name) is not None for name in
                        ('pypdf', 'fitz', 'docx', 'lxml', 'pandas', 'matplotlib', 'networkx', 'mineru', 'paperqa', 'litstudy')},
            'commands': {name: shutil.which(name) is not None for name in ('vale', 'pdftoppm', 'libreoffice')},
            'search_browser_code_network': 'REQUIRES_HOST_DISCOVERY', 'network_tested': False}


def doi_key(value: Any) -> str:
    """保守规范DOI，只作记录去重，不认证远端存在。"""
    text = unquote(str(value or '')).strip().lower()
    text = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', text)
    return text.rstrip(' .')


def title_key(value: Any) -> str:
    """规范题名，保留Unicode字母与数字以减少标点差异。"""
    return ''.join(char for char in html.unescape(str(value or '')).casefold() if char.isalnum())


def normalize(root: Path, inputs: list[str], output: str) -> dict[str, Any]:
    """合并真实CSV记录，保留每次观察及冲突，不伪造元数据核验。

    使用共享文献身份与版本规则，弱匹配保留待核候选。
    输出所有原观察，计数只是候选记录，不是核心/全文或全球覆盖。
    """
    if not inputs:
        error('LITERATURE_INPUTS_REQUIRED')
    rows = []
    for name in inputs:
        with safe(root, name, True).open(encoding='utf-8-sig', newline='') as stream:
            for line, row in enumerate(csv.DictReader(stream), start=2):
                title = str(row.get('title') or '').strip()
                if not title_key(title):
                    error('LITERATURE_TITLE_REQUIRED')
                rows.append({**row, 'title': title, 'observed_input': name, 'observed_line': line})
    records, conflicts, candidates = group_rows(rows, doi_key, title_key, legacy_ids=True)
    result = {'status': 'NORMALIZED_CANDIDATES_ONLY', 'records': records, 'conflicts': conflicts,
              'duplicate_groups': candidates, 'input_record_count': len(rows), 'unique_count': len(records)}
    write_json(root, output, result)
    return {'status': result['status'], 'output': output, 'unique_count': len(records), 'conflict_count': len(conflicts)}


def stats(root: Path, input_name: str, output: str) -> dict[str, Any]:
    """统计当前去重集合，不推断全球分布、作者身份或缺失年份。"""
    records = read_json(root, input_name)['records']
    result = {'scope': 'OBSERVED_RECORD_SET_ONLY', 'record_count': len(records),
              'year': dict(sorted(Counter(str(row.get('year') or 'UNKNOWN') for row in records).items())),
              'venue': dict(Counter(str(row.get('venue') or 'UNKNOWN') for row in records).most_common())}
    write_json(root, output, result)
    return {'status': 'OBSERVED_SET_COUNTS_CREATED', 'output': output, 'record_count': len(records)}


def index_pages(root: Path, input_name: str, output: str) -> dict[str, Any]:
    """校验来源字节后创建新词汇FTS索引，不运行嵌入模型或理解原文。

    只接受真实页级文本，来源页面语义与提取完整性由Agent核对。
    中文FTS分词低召回须单列，索引从不把未覆盖文献当无证据。
    """
    rows = [json.loads(line) for line in safe(root, input_name, True).read_text(encoding='utf-8').splitlines() if line.strip()]
    seen = set()
    hashes: dict[str, str] = {}
    for row in rows:
        key = (row.get('source_id'), row.get('page'))
        if not row.get('source_id') or type(row.get('page')) is not int or row['page'] < 1 or key in seen:
            error('INVALID_OR_DUPLICATE_PAGE')
        seen.add(key)
        name = row.get('source_path')
        if name not in hashes:
            hashes[name] = hashlib.sha256(safe(root, name, True).read_bytes()).hexdigest()
        if row.get('source_sha256') != hashes[name] or not isinstance(row.get('text'), str) or not row['text'].strip():
            error('SOURCE_HASH_OR_PAGE_TEXT_INVALID')
    target = safe(root, output)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb'):
        pass
    connection = sqlite3.connect(target)
    try:
        connection.execute('CREATE VIRTUAL TABLE pages USING fts5(source_id UNINDEXED, page UNINDEXED, source_path UNINDEXED, source_sha256 UNINDEXED, extraction_status UNINDEXED, text)')
        connection.executemany('INSERT INTO pages VALUES(?,?,?,?,?,?)',
                               [(row['source_id'], row['page'], row['source_path'], row['source_sha256'], row.get('extraction_status', 'UNKNOWN'), row['text']) for row in rows])
        connection.commit()
    finally:
        connection.close()
    return {'status': 'LEXICAL_INDEX_CREATED_NOT_SEMANTIC_QA', 'output': output, 'page_count': len(rows)}


def query_pages(root: Path, input_name: str, query: str) -> dict[str, Any]:
    """只读查询并重新核对所命中来源版本，结果保存在调用者授权上下文。"""
    path = safe(root, input_name, True)
    connection = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    try:
        rows = connection.execute("SELECT source_id,page,source_path,source_sha256,extraction_status,snippet(pages,5,'[',']','…',30) FROM pages WHERE pages MATCH ? LIMIT 20", (query,)).fetchall()
    finally:
        connection.close()
    results = []
    for source_id, page, source_path, source_hash, extraction_status, snippet in rows:
        if hashlib.sha256(safe(root, source_path, True).read_bytes()).hexdigest() != source_hash:
            error('INDEX_SOURCE_CHANGED')
        results.append({'source_id': source_id, 'page': page, 'source_sha256': source_hash,
                        'extraction_status': extraction_status, 'snippet': snippet})
    return {'status': 'LEXICAL_MATCHES_REQUIRE_CONTEXT_READING', 'results': results, 'absence_proven': False}


def gate(root: Path, input_name: str, output: str) -> dict[str, Any]:
    """检查完整申请书的机械数量与链接，不认证相关性/原文支持或质量。

    例外只呈现，不能静默放行。下载后的深读、未得全文的人工动作必须
    有实际文件，但文件存在仍不证明科学内容已经充分核实。
    """
    plan = read_json(root, input_name)
    with safe(root, plan['literature'], True).open(encoding='utf-8-sig', newline='') as stream:
        records = list(csv.DictReader(stream))
    evidence = [json.loads(line) for line in safe(root, plan['evidence'], True).read_text(encoding='utf-8').splitlines() if line.strip()]
    ids = {row.get('record_id') for row in records}
    errors = []
    if None in ids or '' in ids or len(ids) != len(records):
        errors.append('LITERATURE_IDS_INVALID')
    normalized, _, _ = group_rows(records, doi_key, title_key, legacy_ids=True)
    if len(normalized) != len(records):
        errors.append('DUPLICATE_LITERATURE_NOT_NORMALIZED')
    if len({row.get('evidence_id') for row in evidence}) != len(evidence) or any(not row.get('evidence_id') or not row.get('claim') or not row.get('source_id') or not row.get('locator') or not re.fullmatch(r'[0-9a-f]{64}', str(row.get('source_sha256', ''))) for row in evidence):
        errors.append('EVIDENCE_FIELDS_OR_IDS_INVALID')
    if len({str(row.get('claim', '')).strip() for row in evidence}) != len(evidence):
        errors.append('DUPLICATE_EVIDENCE_STATEMENTS')
    limits = {'guide_signals': 5, 'directions': 3, 'literature': 50 if plan.get('direction_clear') is True else 80, 'core': 20, 'evidence': 60}
    counts = {'guide_signals': len(plan.get('guide_signals', [])), 'directions': len(plan.get('directions', [])),
              'literature': len(records), 'core': len(set(plan.get('core_record_ids', []))), 'evidence': len(evidence)}
    errors.extend('BELOW_' + key.upper() for key, limit in limits.items() if counts[key] < limit)
    if not set(plan.get('core_record_ids', [])).issubset(ids):
        errors.append('UNKNOWN_CORE_ID')
    priority = plan.get('priority', [])
    priority_ids = [row.get('record_id') for row in priority]
    if not 3 <= len(priority) <= 8 or len(set(priority_ids)) != len(priority_ids):
        errors.append('PRIORITY_COUNT_OR_IDS_INVALID')
    for row in priority:
        if row.get('record_id') not in set(plan.get('core_record_ids', [])):
            errors.append('PRIORITY_NOT_CORE')
        name = row.get('deep_read_path') if row.get('download_status') == 'downloaded' else row.get('manual_action_path')
        if not name or not safe(root, name).is_file():
            errors.append('PRIORITY_READING_OR_ACTION_MISSING')
    if not safe(root, plan['route_status'], True).is_file() or not safe(root, plan['core_html'], True).is_file():
        errors.append('ROUTE_OR_CORE_HTML_MISSING')
    result = {'status': 'INCOMPLETE' if errors else 'MECHANICAL_GATE_SATISFIED', 'counts': counts,
              'requirements': limits, 'errors': sorted(set(errors)), 'exceptions': plan.get('exceptions', []),
              'semantic_review': 'REQUIRED', 'complete_coverage_certified': False}
    write_json(root, output, result)
    return result


def markdown_fragment(text: str) -> str:
    """将有限Markdown渲染为安全基础排版；不解释HTML、链接或复杂数学。

    所有原文先转义，支持标题/列表/矩形表/段落；复杂排版需要宿主工具，
    不将这个轻量派生器宣称完整Markdown或公式渲染器。
    """
    output = []
    table = []
    paragraph = []
    def flush() -> None:
        """完成当前段落与表格，不执行原文标签。"""
        if paragraph:
            output.append('<p>' + '<br>'.join(paragraph) + '</p>')
            paragraph.clear()
        if table:
            output.append('<div class="scroll"><table>')
            for index, row in enumerate(table):
                tag = 'th' if index == 0 else 'td'
                output.append('<tr>' + ''.join(f'<{tag}>{cell}</{tag}>' for cell in row) + '</tr>')
            output.append('</table></div>')
            table.clear()
        return None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('|') and stripped.endswith('|'):
            if paragraph:
                flush()
            if not re.fullmatch(r'[| :\-]+', stripped):
                table.append([html.escape(cell.strip()) for cell in stripped.strip('|').split('|')])
            continue
        if table or not stripped or re.match(r'^#{1,6} ', stripped):
            flush()
        if not stripped:
            continue
        heading = re.match(r'^(#{1,6}) (.*)', stripped)
        if heading:
            level = min(len(heading[1]) + 1, 6)
            output.append(f'<h{level}>' + html.escape(heading[2]) + f'</h{level}>')
        else:
            paragraph.append(html.escape(stripped))
    flush()
    return '\n'.join(output)


def table_cell(value: Any) -> str:
    """表格中的实际HTTPS链接可点击，其他文本先转义，不解释HTML。"""
    text = str(value)
    parts = []
    start = 0
    for match in re.finditer(r'https?://[^\s<>"\u3000]+', text):
        parts.append(html.escape(text[start:match.start()]))
        url = html.escape(match.group(), quote=True)
        parts.append(f'<a href="{url}" rel="noreferrer">{url}</a>')
        start = match.end()
    parts.append(html.escape(text[start:]))
    return ''.join(parts)


def html_delivery(root: Path, input_name: str, output: str) -> dict[str, Any]:
    """从已审计划与实际源生成新HTML集，不生成科研结论、不覆盖旧稿。

    支持安全源副本、入口/互链与可读表格；渲染/科学充分性另核。
    外部资料不得借助内容注入可执行标签或不受控本地链接。
    """
    plan = read_json(root, input_name)
    pages = plan['pages']
    if not isinstance(pages, list) or not 1 <= len(pages) <= 8:
        error('INVALID_DELIVERY_PAGES')
    ids = [page.get('id') for page in pages]
    if any(not isinstance(value, str) or not re.fullmatch(r'[a-z0-9_-]+', value) for value in ids) or len(set(ids)) != len(ids):
        error('INVALID_DELIVERY_PAGE_ID')
    content = [(page, safe(root, page['source'], True).read_text(encoding='utf-8')) for page in pages]
    teaching = Path(__file__).resolve().parents[1] / 'SCIENTIFIC_WORKFLOW_START_HERE.html'
    if not teaching.is_file():
        error('LOCAL_TEACHING_MANUAL_MISSING')
    destination = safe(root, output)
    # 保持手册在项目根，避免复制后使其相对链接失效。
    def teaching_href(parent: Path) -> str:
        try:
            return quote(Path(os.path.relpath(teaching, parent)).as_posix(), safe='/')
        except ValueError:
            return html.escape(teaching.as_uri(), quote=True)

    destination.mkdir(parents=True, exist_ok=False)
    (destination / 'html').mkdir()
    (destination / 'sources').mkdir()
    style = 'body{font:16px/1.8 system-ui,sans-serif;max-width:1080px;margin:auto;padding:28px;color:#203747}nav a{margin-right:16px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #d7e0e8;padding:10px;text-align:left;vertical-align:top}.scroll{overflow:auto}.boundary{background:#fff4d9;padding:16px}h1{line-height:1.4}a{color:#14699a}@media print{nav{display:none}body{padding:0}}'
    def document(title: str, body: str) -> str:
        """只接收已转义/受控HTML片段。"""
        return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + html.escape(title) + '</title><style>' + style + '</style></head><body>' + body + '</body></html>'
    navigation = '<nav>' + ''.join(f'<a href="{page["id"]}.html">{html.escape(page["title"])}</a>' for page in pages) + '</nav>'
    boundary = '<p class="boundary">' + html.escape(str(plan['boundary'])) + '</p>'
    for page, text in content:
        body = f'<a href="../IMPORTANT_CONCLUSIONS_START_HERE.html">结论入口</a> · <a href="{teaching_href(destination / "html")}">教学手册</a>'
        body += navigation + '<h1>' + html.escape(page['title']) + '</h1>' + boundary + markdown_fragment(text)
        table = page.get('table', [])
        if table:
            keys = list(dict.fromkeys(key for row in table for key in row))
            body += '<div class="scroll"><table><tr>' + ''.join('<th>' + html.escape(key) + '</th>' for key in keys) + '</tr>'
            body += ''.join('<tr>' + ''.join('<td>' + table_cell(row.get(key, '')) + '</td>' for key in keys) + '</tr>' for row in table) + '</table></div>'
        body += f'<p>权威源：<a href="../sources/{page["id"]}.md">Markdown</a></p>'
        (destination / 'html' / (page['id'] + '.html')).write_text(document(page['title'], body), encoding='utf-8')
        (destination / 'sources' / (page['id'] + '.md')).write_text(text, encoding='utf-8')
    entry = '<h1>' + html.escape(plan['title']) + '</h1><p>' + html.escape(plan['conclusion']) + '</p>' + boundary + '<ol>'
    entry += ''.join(f'<li><a href="html/{page["id"]}.html">{html.escape(page["title"])}</a></li>' for page in pages) + f'</ol><a href="{teaching_href(destination)}">教学手册</a>'
    (destination / 'IMPORTANT_CONCLUSIONS_START_HERE.html').write_text(document(plan['title'], entry), encoding='utf-8')
    return {'status': 'HTML_CREATED_REQUIRES_CONTENT_AND_VISUAL_REVIEW', 'output': output,
            'page_count': len(pages), 'visual_review': 'NOT_RUN'}


def main() -> int:
    """命令返回可核验状态；query正文属于授权语料上下文，不是公开日志。"""
    parser = argparse.ArgumentParser(description='科研记录工具')
    parser.add_argument('command', choices=('probe', 'normalize', 'stats', 'index', 'query', 'gate', 'html'))
    parser.add_argument('root', type=Path, nargs='?')
    parser.add_argument('--input')
    parser.add_argument('--inputs', nargs='+')
    parser.add_argument('--output')
    parser.add_argument('--query')
    args = parser.parse_args()
    try:
        if args.command == 'probe':
            result = probe()
        else:
            if args.root is None:
                error('RUN_ROOT_REQUIRED')
            if args.command == 'normalize':
                result = normalize(args.root, args.inputs or [], args.output)
            elif args.command == 'stats':
                result = stats(args.root, args.input, args.output)
            elif args.command == 'index':
                result = index_pages(args.root, args.input, args.output)
            elif args.command == 'query':
                result = query_pages(args.root, args.input, args.query)
            elif args.command == 'gate':
                result = gate(args.root, args.input, args.output)
            else:
                result = html_delivery(args.root, args.input, args.output)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        print(json.dumps({'status': 'ERROR', 'code': 'INPUT_PATH_SCHEMA_OR_RUNTIME_ERROR'}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 3 if result.get('status') == 'INCOMPLETE' else 0


if __name__ == '__main__':
    raise SystemExit(main())
