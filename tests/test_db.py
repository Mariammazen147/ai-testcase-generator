from tcgen.db import SuiteRepository
from tcgen.service import generate_suite


def test_save_list_get_delete(settings, story_text, tmp_path):
    repo = SuiteRepository(f"sqlite:///{tmp_path / 'nested' / 'suites.db'}")
    suite = generate_suite(story_text, provider="rule-based", settings=settings)

    first = repo.save(suite)
    second = repo.save(suite.model_copy(update={"title": "Second"}))

    history = repo.history()
    assert [item.id for item in history] == [second, first]  # newest first
    assert history[1].case_count == len(suite.cases)
    assert history[1].coverage_percent == 100.0

    loaded = repo.get(first)
    assert loaded.cases == suite.cases
    assert loaded.criteria == suite.criteria

    assert repo.delete(first) is True
    assert repo.get(first) is None
    assert repo.delete(first) is False
    assert (tmp_path / "nested" / "suites.db").exists()
    repo.close()


def test_list_respects_limit(settings, story_text):
    repo = SuiteRepository(settings.database_url)
    suite = generate_suite(story_text, provider="rule-based", settings=settings)
    for _ in range(3):
        repo.save(suite)
    assert len(repo.history(limit=2)) == 2
    repo.close()
