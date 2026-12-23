"""생성된 교안에서 발표자 메모를 빼고 배포용 index.html로 복사합니다."""

import argparse
import re
from pathlib import Path


def copy_for_publish(source, publish_dir):
    source = Path(source)
    destination = Path(publish_dir) / "index.html"
    if source.resolve() == destination.resolve():
        raise ValueError("원본 HTML과 배포용 index.html의 경로를 다르게 지정합니다.")

    html = source.read_text(encoding="utf-8")
    public_html = re.sub(r'(<section class="slide") data-note="[^"]*"', r"\1", html)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(public_html, encoding="utf-8")
    print(f"publish copy -> {destination}")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="생성된 강사용 HTML")
    parser.add_argument("publish_dir", type=Path, help="배포용 index.html을 둘 폴더")
    args = parser.parse_args()
    copy_for_publish(args.source, args.publish_dir)
