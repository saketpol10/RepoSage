import io
import tarfile

import pytest

from app.services import ingestion
from app.services.ingestion import chunk_file


def assert_lines_match(content, chunks):
    lines = content.split("\n")
    for c in chunks:
        cited = "\n".join(lines[c["start_line"] - 1 : c["end_line"]])
        assert c["content"] in cited, (c["start_line"], c["end_line"])


@pytest.mark.parametrize("ext", [".py", ".md", ".txt", ".js"])
def test_cited_lines_contain_the_chunk(ext):
    # Short lines make consecutive chunks overlap
    content = "\n".join(f"value_{i} = compute({i})" for i in range(600))
    chunks = chunk_file(content, ext, f"f{ext}")
    assert len(chunks) > 3
    assert_lines_match(content, chunks)
    starts = [c["start_line"] for c in chunks]
    assert starts == sorted(set(starts))


def test_real_source_file_lines():
    content = open(ingestion.__file__).read()
    assert_lines_match(content, chunk_file(content, ".py", "ingestion.py"))


def test_repeated_blocks_keep_moving_forward():
    content = "\n\n".join(["def f():\n" + "    x = 1\n" * 40] * 20)
    chunks = chunk_file(content, ".py", "f.py")
    assert_lines_match(content, chunks)
    assert chunks[-1]["start_line"] > chunks[0]["start_line"]


def test_extract_files_filters_and_strips_root():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path, data in {
            "o-r-abc/README.md": b"# hi",
            "o-r-abc/src/a.py": b"x = 1",
            "o-r-abc/tests/test_a.py": b"skip",
            "o-r-abc/logo.png": b"skip",
            "o-r-abc/blob": b"\x00\x01",
            "o-r-abc/huge.txt": b"a" * 150_001,
        }.items():
            info = tarfile.TarInfo(path)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    buf.seek(0)
    assert ingestion.extract_files(buf) == [("README.md", "# hi"), ("src/a.py", "x = 1")]


def test_invalid_url_rejected():
    with pytest.raises(ValueError):
        ingestion.parse_github_url("https://gitlab.com/a/b")
    assert ingestion.parse_github_url("https://github.com/a/b.git") == ("a", "b")
