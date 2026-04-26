# tanuneko

Tanuneko Agent Skills の傘コマンドです。

## 利用可能なスキル

- `mttr [keyword]` — PagerDuty インシデントから DoRA MTTR を計算

## 使用例

- `/tanuneko mttr` — 過去30日間の全インシデントの MTTR を計算
- `/tanuneko mttr nekoxsrvx1 cronjob` — サービス名・タイトルでフィルターして MTTR を計算

!PYTHONIOENCODING=utf-8 python -m tanuneko $ARGUMENTS
