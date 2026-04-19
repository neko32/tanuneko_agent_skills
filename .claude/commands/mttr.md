# MTTR

PagerDuty のインシデントデータから DoRA メトリクスの MTTR（Mean Time To Recovery）を計算します。

過去 30 日間の resolved なインシデントを取得し、各インシデントの created_at から last_status_change_at（resolved 時刻）までの時間を算出して平均を求めます。

事前条件: 環境変数 `NEKOKAN_CONF_DIR` が設定されており、`$NEKOKAN_CONF_DIR/pagerduty/API/PAGERDUTY_API_KEY` に PagerDuty API キーが存在すること。

!PYTHONIOENCODING=utf-8 python skills/mttr/mttr.py $ARGUMENTS
