"""Measure actual search SQL on fictional rows; roll back all benchmark data."""
import json
import statistics
from pathlib import Path
from time import perf_counter

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.database import database_url
from backend.models import Issue, Project, Workspace
from backend.search import IssueQuery, issue_page


def main():
    url = database_url(test=True)
    if not make_url(url).database.endswith('_test'):
        raise RuntimeError('Measurements require the dedicated _test database.')
    engine = create_engine(url)
    reports = {}
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode='create_savepoint') as session:
            workspace = Workspace(name='Fictional search measurements'); session.add(workspace); session.flush()
            projects = [Project(workspace_id=workspace.id, name=f'Measurement {i}') for i in range(3)]
            session.add_all(projects); session.flush()
            session.add_all([Issue(project_id=projects[i // 5000].id, title=f'Fictional checkout {i}',
                description='Rare literal 50%_case' if i % 97 == 0 else 'Ordinary generated description',
                status=['todo', 'in_progress', 'done'][i % 5 % 3],
                priority=['low', 'medium', 'high'][i % 7 % 3]) for i in range(15000)])
            session.flush()
            connection.exec_driver_sql('ANALYZE issues')
            pid = projects[0].id
            first = issue_page(session, pid, IssueQuery())
            ids = [item.id for item in issue_page(session, pid, IssueQuery(limit=100))['items']]
            cases = {
                'first_page': IssueQuery(),
                'combined_filters': IssueQuery(status='done', priority='high', unassigned=True),
                'literal_substring': IssueQuery(q='50%_case'),
                'continuation': IssueQuery(before_id=ids[-1], through_id=first['through_id']),
            }
            for name, query in cases.items():
                captured = []
                def capture(conn, cursor, statement, parameters, context, executemany):
                    captured.append((statement, parameters))
                event.listen(connection, 'before_cursor_execute', capture)
                result = issue_page(session, pid, query)
                event.remove(connection, 'before_cursor_execute', capture)
                durations = []
                for _ in range(30):
                    start = perf_counter(); issue_page(session, pid, query)
                    durations.append((perf_counter() - start) * 1000)
                plans = []
                for statement, params in captured:
                    plan = connection.exec_driver_sql('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' + statement, params).scalar()[0]
                    def indexes(node):
                        return ([node['Index Name']] if 'Index Name' in node else []) + [item for child in node.get('Plans', []) for item in indexes(child)]
                    plans.append({'planning_ms': plan['Planning Time'], 'execution_ms': plan['Execution Time'],
                        'root': plan['Plan']['Node Type'], 'indexes': indexes(plan['Plan']),
                        'shared_hit_blocks': plan['Plan'].get('Shared Hit Blocks', 0),
                        'shared_read_blocks': plan['Plan'].get('Shared Read Blocks', 0)})
                reports[name] = dict(matching=result['total'], returned=len(result['items']),
                    median_ms=round(statistics.median(durations), 3), p95_ms=round(sorted(durations)[28], 3), sql_plans=plans)
        transaction.rollback()
    engine.dispose()
    report = dict(fixture_rows=15000, projects=3, rows_per_project=5000, runs_per_case=30,
        conditions='Local Windows loopback PostgreSQL; one client; warm cache; Python query function including counts and row materialization, excluding HTTP; fictional fixture rolled back.',
        cases=reports)
    Path('docs/search-measurements.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({name: {key: value for key, value in row.items() if key != 'sql_plans'} for name, row in reports.items()}, indent=2))


if __name__ == '__main__':
    main()
