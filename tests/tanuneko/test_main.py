from __future__ import annotations

from unittest.mock import patch

import pytest

from tanuneko.__main__ import _build_parser, main


class TestBuildParser:
    def test_mttr_command_no_keyword(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["mttr"])
        assert args.command == "mttr"
        assert args.keyword is None

    def test_mttr_command_with_keyword(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["mttr", "nekoxsrvx1"])
        assert args.command == "mttr"
        assert args.keyword == "nekoxsrvx1"

    def test_no_command_raises(self) -> None:
        parser = _build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args([])

    def test_unknown_command_raises(self) -> None:
        parser = _build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["unknown"])


class TestMain:
    def test_mttr_no_keyword(self) -> None:
        with patch("tanuneko.__main__.mttr_run") as mock_run:
            main(["mttr"])
        mock_run.assert_called_once_with(keyword=None)

    def test_mttr_with_keyword(self) -> None:
        with patch("tanuneko.__main__.mttr_run") as mock_run:
            main(["mttr", "nekoxsrvx1 cronjob"])
        mock_run.assert_called_once_with(keyword="nekoxsrvx1 cronjob")

    def test_no_args_exits(self) -> None:
        with pytest.raises(SystemExit):
            main([])

    def test_unknown_command_exits(self) -> None:
        with pytest.raises(SystemExit):
            main(["unknown"])
