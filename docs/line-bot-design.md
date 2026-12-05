# LINE ボットで家計の表を見て直す 設計書

2026-12-05 作成。
要件定義は docs/line-bot-requirements.md を正とする。

## 要点
- 家計の表を Notion から Pi の中のファイルに移し、LINE のボタンで見て直せるようにする。作業は5回に分けて出し、今から順に進め、Notion からの乗り換えは 12/23 の21時の実行までに終える。
- 決めること: 1日2回の定時の処理を、いまの管理者の権限から閣下のふだんのユーザーへ移すか。来月の支払いの行を、今月の支払いの行と同じ符号で持つか。どちらも推奨は「そうする」。
- 変わること: 給料日の表と月初の残高は Pi のファイルで持つ。LINE で表を開き、行を押して金額を送れば直り、ボタンで最新の値に取り直せる。最初の2回は定時の処理に触れない。
- 守ること: 定時の通知の中身と時刻、給料日の判定、マネーフォワードからの取得の仕方は変えない。Pi で動く処理に新しい部品は足さず、費用は0円のままにする。

## 決めること
**1. 定時の実行を riku の crontab へ移すか**
- crontab
  - 決めた時刻にコマンドを動かす Linux の予定表を指す。ユーザーごとに持つ
- root
  - Pi の管理者のユーザーを指す。riku は閣下がふだん使うユーザーを指す

推奨は、root の crontab の行を消し、同じ行を riku の crontab に足すことにする。
受け口のサーバーと定時の実行が、同じ保存ファイルとロックのファイルを使うため、持ち主をそろえる。
root が先に保存ファイルを作ると、riku で動くサーバーが書き込めなくなる。
サーバーを root で動かす案は、外から届く口が管理者の権限を持つため採らない。
移すのは第3段より前とし、第1段の期間中に移して定時の実行を1回以上見届ける。
戻し方は、riku の行を消して root の行を戻すことになる。

**2. 来月の支払いの行の符号を今月の支払いと同じにするか**
- 符号
  - 閣下が送った正の数に掛ける +1 か -1 を指す。行ごとに持つ

推奨は、来月の支払いの符号を、同じ表の今月の支払いの符号に合わせることにする。
どちらも三井住友カードの支払いで、性質が同じため、同じ符号にする。
来月の支払いは給料日に0で作るため、値から符号を読めない。
符号は行の属性として持ち、Notion の表を写すときに1回だけ決め、以後は前の月の表から引き継ぐ。
ほかの行は、0でなければその値の符号を使い、0なら資産の行を正、それ以外を負とする。
写す処理は、来月の支払いの値が0でなく、今月の支払いと符号が逆なら止まり、その2行を示す。

## 変わること
表の置き場所が Notion から Pi の中の SQLite のファイルに変わる。
- SQLite
  - 1つのファイルに表を保存する、Python に標準で付くデータベースを指す

LINE から届くメッセージは、Pi で常に動く受け口のサーバーが受ける。
- 受け口
  - LINE がメッセージやボタンの操作を送ってくる先の URL を指す。LINE では Webhook と呼ぶ

外からは Cloudflare Tunnel で https://mf-line.rrrrrrr777.com/line/webhook の1経路だけを出す。
- Cloudflare Tunnel
  - Pi から Cloudflare へ内側からつなぎ、外から来た HTTPS のリクエストを Pi に届ける仕組みを指す。Pi では cloudflared というプログラムが動く

| 項目 | 今 | 変更後 |
|---|---|---|
| 月初の残高の読み先 | Notion | Pi の SQLite |
| 給料日の表を作る先 | Notion | Pi の SQLite |
| 1回だけ作る仕組み | month-page-id.json の作成日 | 月ごとに1行の一意の鍵 |
| 固定の値の出どころ | .env | 前の月の表 |
| 表を見る・直す | Notion | LINE のボタン |
| 取り直す | 定時だけ | 定時と LINE の更新 |
| 定時の実行のユーザー | root の見込み | riku |

具体例を示す。
- リッチメニュー
  - トーク画面の下に常に出る、画像に押せる範囲を割り当てたメニューを指す
- Flex Message
  - 行と列を組めるカード型の LINE のメッセージを指す

閣下がリッチメニューの「今月」を押すと、12月度の表が Flex Message で返る。
家賃の行を押し、85000 と送ると、家賃が -85,000円で保存され、直した表が返る。
12/25 の定時の実行は、この表から家賃を引き継いで1月度の表を作る。

一般的な LINE ボットとの違いを1つ書く。
フレームワークを使わず、Python の標準の http.server で受ける。
受ける経路が1つで、使うのが閣下1人のため、これで足りる。

## 守ること
- push
  - ボットから自分で送るメッセージを指す。月200通に数える。届いたメッセージへの返事は reply と呼び、数えない
- LogRelay
  - 閣下が作った、エラーを別の LINE チャネルで知らせる部品を指す。今の main.py が使う

- 12時と21時の定時の実行は、どの段の後も今どおり動く
- 定時の通知の文面は今と同じにする
- 給料日の判定、マネーフォワードへのログインと取得の処理は変えない
- 給料日の表は月に1つだけ作る。作るのは定時の実行だけで、更新では作らない
- 表の値は、給料日に作るときと閣下が直すとき以外に書き換えない
- 閣下以外の送信者と、署名の合わないリクエストは処理しない
- push は月200通に収める。更新は、残りの定時の通知の分を食う前に断る
- Notion の過去の表は消さない。写すときも読むだけにする
- Pi で動く処理に新しい Python のライブラリは足さない。Pi で rye を動かさずに済ませる
- 追跡中の month-page-id.json は、どの段でも変えず消さない。Pi では手元で書き換わっており、変えると `git pull` が止まる。第3段の戻しにも要る
- .env、cookies.pkl、トークンはリポジトリに入れない

## 詳細

### 1. 段階の分け方
1段を1つの PR にする。
第1段と第2段は新しいファイルだけを足し、main.py に触れない。
そのため、この2段の間も定時の実行は今のコードのまま動く。
- systemd
  - Pi の起動時にプログラムを立ち上げ、落ちたら立ち上げ直す仕組みを指す
- ロック
  - 1つのファイルに印を付け、同時に1つの処理だけが進むようにする仕組みを指す。Python 標準の `fcntl.flock` を使う

| 段 | 中身 | main.py | 戻し方 |
|---|---|---|---|
| 1 受け口 | 署名、送信者、systemd、Tunnel | 変えない | サービス停止、Webhook オフ |
| 2 表と入力 | SQLite、表示、入力、過去の月、写す処理、リッチメニュー | 変えない | revert、サービス再起動 |
| 3 切り替え | main.py を SQLite へ、Notion を写す | 変える | revert、直した値を Notion へ |
| 4 更新 | 更新のボタン、ロック、枠の確認 | 変える | revert |
| 5 片付け | 写す処理と Notion の環境変数を消す、README | 変える | revert |

各段を Pi に出す手順は共通にする。

```sh
cd /home/riku/RRRRRRR777/ParseMoneyForward
git pull
sudo systemctl restart parsemoneyforward-webhook
```

「最新」を押してから数分の間は出さない。出し直しで、動いている更新が止まるためである。
第3段だけは、21時の実行が終わってから次の12時までの間に出し、続けて Notion の表を写す。
第3段の戻し方では、切り替えの後に LINE で直した値を、閣下が Notion に手で入れ直す。
今の表の値は次のコマンドで出せる。

```sh
.venv/bin/python -m parsemoneyforward.store --print-current
```

第3段の後に給料日を越えてから戻す場合は、Notion に新しい月の表が無いため、閣下が Notion に手で作る。

### 2. 第1段: 外から確かめられない部分を先に通す
第1段では、受け口が LINE から届くことだけを確かめる。
受け口は、署名が合えば 200 を返し、イベントには何もしない。
LINE Developers の「検証」ボタンは、イベントが空の一覧を送る。公式の文書で確かめた。
- 検証ボタン
  - LINE Developers の Messaging API 設定で、Webhook URL に試しのリクエストを送るボタンを指す
「検証」で成功と出れば、Tunnel、TLS、署名の3つが通ったことになる。

署名の検証と操作の処理は、受け口の置き場所に依存しない純粋な関数にする。

| 関数 | 入力 | 出力 |
|---|---|---|
| `verify_signature` | 秘密、本文のバイト列、ヘッダー | 真偽 |
| `handle_event` | イベント、保存先、現在時刻、閣下の ID | 返信の一覧と操作 |

`handle_event` は HTTP も LINE の API も呼ばない。
返す値を受け口が LINE の API へ送るため、テストは保存先を一時ファイルにするだけで済む。

### 3. 受け口のサーバー
Python 標準の `http.server.HTTPServer` を1スレッドで使う。
理由は3つある。
- 新しいライブラリが要らず、Pi で rye を動かさずに済む
- 本文の生のバイト列をそのまま読め、署名の検証に使える
- 1スレッドなので、同じ処理が同時に2つ動かず、SQLite の書き込みが重ならない

Python の公式文書は http.server を本番向けとしていない。
そのため次の制限を入れる。
- 127.0.0.1 の 8787 番だけで待ち受ける。家の LAN にも出さない
- POST の `/line/webhook` 以外は 404 を返す
- 本文が 64KB を超えれば 413 を返し、読まない
- 接続の待ち時間を10秒で切る

1件のリクエストは次の順で扱う。
1. 署名を `hmac.compare_digest` で比べる。合わなければ 401 を返し、本文を解釈しない。ログに1行だけ残す
2. 合えば先に 200 を返す
3. イベントごとに、処理済みかを確かめる
4. 送信元が個人のトークで、userId が `USER_ID` と同じものだけを処理する。ほかは何も返さない
5. 処理中の例外は LogRelay で知らせ、次のイベントへ進む

チャネルシークレットは新しい環境変数 `LINE_CHANNEL_SECRET` で渡す。
- チャネルシークレット
  - LINE が署名に使う鍵を指す。LINE Developers のチャネル基本設定にある

常駐は systemd で行う。
リポジトリに `deploy/parsemoneyforward-webhook.service` を置く。

```ini
[Unit]
Description=ParseMoneyForward LINE webhook
After=network-online.target

[Service]
User=riku
WorkingDirectory=/home/riku/RRRRRRR777/ParseMoneyForward
Environment=PYTHONPATH=/home/riku/RRRRRRR777/ParseMoneyForward/src
ExecStart=/home/riku/RRRRRRR777/ParseMoneyForward/.venv/bin/python -m parsemoneyforward.webhook
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Tunnel の設定は `deploy/cloudflared-config.yml` に置き、出す経路を1つに絞る。

```yaml
tunnel: <TUNNEL_UUID>
credentials-file: /etc/cloudflared/<TUNNEL_UUID>.json
ingress:
  - hostname: mf-line.rrrrrrr777.com
    path: ^/line/webhook$
    service: http://127.0.0.1:8787
  - service: http_status:404
```

足すファイルは次のとおりにする。

| ファイル | 役目 |
|---|---|
| `src/parsemoneyforward/webhook.py` | HTTP、LINE の API 呼び出し |
| `src/parsemoneyforward/bot.py` | 署名と操作の純粋な関数 |
| `src/parsemoneyforward/store.py` | SQLite の読み書き |
| `src/parsemoneyforward/flex.py` | 表のメッセージの組み立て |
| `src/parsemoneyforward/joblock.py` | 取得の処理のロック |
| `src/parsemoneyforward/import_notion.py` | Notion を写す。第5段で消す |

新しいモジュールは main.py を import しない。
main.py は import しただけで Selenium を読み込み、LogRelay を作るため、避ける。

新しいモジュールは `from parsemoneyforward import store` の形で読み込む。
ところが今の cron は `python src/parsemoneyforward/main.py` とパスで動かす。
この形では、パッケージが .venv に入っていないと import が失敗し、第3段で定時の実行が止まる。
そのため、cron のスクリプトと systemd の両方で `PYTHONPATH` にリポジトリの `src` を入れる。
こうすれば、パッケージが .venv に入っているかどうかに左右されない。
スクリプトへの1行の追加は、第3段の手作業の中で行う。

### 4. 保存先
SQLite のファイルはリポジトリ直下の `parsemoneyforward.db` とし、.gitignore に足す。
ジャーナルは既定の方式のままにする。
WAL の方式は消えない付属ファイルを作り、持ち主が食い違う元になるため、使わない。
書き込みが重なったときのため、待ち時間を5秒にする。

| 表 | 列 | 役目 |
|---|---|---|
| `monthly_tables` | month、created_on、origin | 月ごとの表 |
| `table_rows` | month、key、position、name、amount、sign | 表の9行 |
| `last_fetch` | fetched_at、current_expense | 最後に取った値 |
| `pending_input` | month、row_key、expires_at | 入力待ち |
| `processed_events` | webhook_event_id、received_at | 処理済みのイベント |

月の鍵は、Notion の表の題と同じ「月度」とし、`2026-12` の形で持つ。
給料日が 2026-12-25 なら、作る表の月は `2027-01` になる。
今の main の `create_database` と同じく、作る日に1か月を足して決める。
今月の表は、month が最も新しい表とする。
今の month-page-id.json が最後に作った表を指すのと同じになる。

`monthly_tables` の month を主キーにする。
給料日の表は、表と9行を1つのトランザクションで入れる。
- トランザクション
  - 複数の書き込みを、全部入るか全部入らないかのどちらかにする仕組みを指す
同じ月の表が既にあれば何もしない。
そのため、month-page-id.json の作成日で同じ日の再実行を省く仕組みは要らなくなる。

`last_fetch` と `pending_input` は1行だけ持つ。
`processed_events` は7日より古い行を、書き込みのついでに消す。

9行の決まりはコードの定数で持つ。

| key | 名前 | 給料日の値 | 前の表が無いとき |
|---|---|---|---|
| food | お自炊 | 引き継ぐ | FOOD_EXPENSE |
| fixed | 固定費 | 引き継ぐ | FIXED_COST |
| rent | 家賃 | 引き継ぐ | HOUSE_RENT |
| next_card | 来月の支払い | 0 | 0 |
| this_card | 今月の支払い | カードの値 | カードの値 |
| savings | 貯金 | 引き継ぐ | SAVINGS か0 |
| rakuten | 楽天銀行 | 引き継ぐ | RAKUTEN_BANK |
| house_bank | お家銀行 | 引き継ぐ | HOUSE_BANK |
| bank | 銀行預金 | 銀行の値 | 銀行の値 |

カードと銀行の値は、今のコードと同じく三井住友カードと三井住友銀行の値をそのまま入れる。

今の `CreateMonthlyBalancePage` は次のように置き換える。
クラス名と `today`、`is_payday`、`get_value_from_dict` は残す。

| 今の処理 | 置き換え先 |
|---|---|
| `create_database`、`create_page` | `store.create_payday_table` |
| `get_database`、`read_current_month_balance` | `store.current_balance` |
| month-page-id.json の読み書き | 使わない |
| .env の5つの値 | 前の表が無いときだけ使う |
| 合計の計算 | 9行の amount の合計 |

給料日の9行は純粋な関数 `build_payday_rows` で組む。
入力は前の月の行、マネーフォワードの値、環境変数とし、出力は9行とする。
`main` は、給料日なら `build_payday_rows` の結果を保存し、そのあと今月の表の合計を返す。
コンストラクタは Notion のトークンの代わりに保存先を受け取る。
保存先に表が1つも無いときは、0を返さずに例外にし、LogRelay で知らせる。
0を返すと、誤ったラッキーマネーを黙って通知するため、止める。

### 5. 行ごとの符号
行ごとに符号の列 `sign` を持つ。
閣下が送った数は正の数として読み、`sign` を掛けて保存する。
給料日に作る表は、全行の `sign` を前の月の表から引き継ぐ。
前の表が無いときは、環境変数の値の符号を使い、0なら資産の行を正、それ以外を負とする。

最初の `sign` は、Notion の表を写すときに次の順で決める。
1. 来月の支払いは、今月の支払いの符号に合わせる。決めること2の推奨による
2. ほかの行は、0でなければその値の符号を使う
3. 0なら、楽天銀行、お家銀行、銀行預金を正、それ以外を負とする

写す処理は、来月の支払いの値が0でなく、今月の支払いと符号が逆なら止まる。
今月の Notion の表は 給料日の表の修正([#27](https://github.com/RRRRRRR-777/ParseMoneyForward/pull/27))より前のコードで作られた。
そのため来月の支払いには、今月の支払いを打ち消す古い計算の値が入っている見込みがある。
2026-12-05 に閣下が、Notion の来月の支払いの今の値は正しいと確かめた。

カードの値の符号は、マネーフォワードの画面の表示から読んでおり、正か負かを確かめていない。
写す処理が今月の支払いの符号を表示するので、閣下がそこで確かめる。

### 6. 表示
表は Flex Message のバブル1通で返す。
- バブル
  - Flex Message のカード1枚を指す

| 部分 | 中身 |
|---|---|
| 見出し | 12月度の表 |
| 本体 | 9行。名前、金額、「直す」 |
| 区切りの下 | 月初の残高、ラッキーマネー、現在の支出、取得時刻。月初の残高とラッキーマネーは9行より大きく太く出す |

各行の箱そのものに postback の action を付け、行のどこを押しても入力に進む。
- postback
  - ボタンを押すと、決めた文字列がボットにだけ届く LINE の仕組みを指す。トークには文字が残らない
ラッキーマネーは、表示のたびに、今月の表の合計に `last_fetch` の現在の支出を足して出す。
今の `calculate_balance` と同じ足し方にする。
そのため、行を直すとラッキーマネーもすぐ変わる。
`last_fetch` が無いときは「未取得」と出す。

過去の月の表は、同じ組み方で「直す」を外し、区切りの下は月初の残高の1行だけを出す。
ラッキーマネー、現在の支出、取得時刻は今の値なので、過去の月には出さない。
過去の月は直せない。

30KB に収まることは自動テストで確かめる。
9行すべてを -999,999,999 にし、JSON を UTF-8 にしたバイト数が 30,000 以下であることを確かめる。
9行の表は、組み方から見て 5KB 前後になる見込みとする。

過去の月はクイックリプライで選ぶ。
- クイックリプライ
  - メッセージの下に出る、押せる小さなボタンの列を指す。13個まで置ける
新しい順に12か月を出し、13個目に「前へ」を置く。
「前へ」を押すと、その前の12か月を出す。
そのため、何か月たっても全部の月を選べる。

### 7. 入力
postback の data は URL のクエリの形にする。

| 操作 | data |
|---|---|
| 表 | `a=table` |
| 月を選ぶ | `a=months` か `a=months&before=2026-01` |
| 過去の月の表 | `a=table&m=2026-11` |
| 行を直す | `a=edit&m=2026-12&r=rent` |
| 取り消す | `a=cancel` |
| 更新 | `a=refresh` |

いちばん長い data でも 40 文字ほどで、300 文字の上限に収まる。

行を押すと、`pending_input` に月と行を入れ、期限を10分後にする。
ボットは「家賃 今は -85,000円 金額を送る」と返し、クイックリプライに「取り消す」を置く。
`m` が今月でなければ、古い表のボタンとして扱い、直さずに今月の表を返す。
給料日をまたいで古いメッセージのボタンを押した場合に当たる。

入力待ちは次のときに消す。
- 金額を保存したとき
- 「取り消す」かリッチメニューのボタンを押したとき
- 別の行を押したとき。新しい行の入力待ちに置き換える
- 期限を過ぎたとき

数字の読み取りは純粋な関数 `parse_amount` で行う。
1. 全角を半角にそろえ、前後の空白を除く
2. カンマを除く
3. 1〜9桁の数字だけなら、その整数を返す
4. それ以外は読めないものとする

0は受け付け、その行を0にする。
マイナスの付いた数は読めないものとして扱い、「正の数で送る」ともう一度聞く。
読めないときは入力待ちを残し、期限も延ばさない。
入力待ちが無いときに閣下が文字を送ると、「表のボタンから行を選ぶ」と返す。

すべての返事は reply で返し、push の枠を使わない。

イベントの重複は `processed_events` で防ぐ。
webhookEventId を `INSERT OR IGNORE` で入れ、入らなければ処理済みとして飛ばす。

### 8. 更新
受け口は、更新の postback を次の順で扱う。
1. 入力待ちを消す
2. push の枠を確かめる。足りなければ「今月の通知の枠が残り少ないため取り直さない」と返す
3. ロックを待たずに取りにいく。取れなければ「実行中」と返す
4. 取れたら、取得の処理を別のプロセスで起こし、ロックのファイル記述子を渡す
5. 受け口側の記述子を閉じ、「取り直しを始めた 数分後に届く」と返す

- ファイル記述子
  - 開いたファイルを指す番号を指す。子のプロセスに渡すと、ロックも一緒に渡る

ロックのファイルはリポジトリ直下の `job.lock` とし、.gitignore に足す。
受け口がロックを取ってから子に渡すので、「始めた」と返した時点で、ほかの処理は動けない。
子は `subprocess.Popen` の `pass_fds` と `start_new_session` で起こす。
子は終わるとロックを手放す。
ただし、受け口のサービスを止めると、systemd は既定で同じサービスの子も止める。
そのため、更新の途中で受け口を出し直すと、その更新の結果は届かない。
子が止まった場合も、ロックは手放される。
子の出力はリポジトリ直下の `refresh.log` に書き、.gitignore に足す。
今の main は口座の値を標準出力に書くため、リポジトリに入らないようにする。

定時の実行は、main.py の中でロックを取る。
定時の実行はロックが空くまで最大15分待ち、待ってから取得を始める。
定時の通知を落とさないため、待つ。
15分で取れなければ、LogRelay で知らせて終わる。

二度押しは、2回目がロックを取れずに「実行中」と返る。
LINE の再送は既定で無効で、届いても webhookEventId で飛ばす。

取得の処理は、定時と更新で同じ `main` を使い、引数 `--refresh` だけで分ける。

| 項目 | 定時 | 更新 |
|---|---|---|
| ロック | 15分待って取る | 受け口から受け取る |
| 給料日の表を作る | 作る | 作らない |
| last_fetch を書く | 書く | 書く |
| 結果の通知 | push | 同じ文面の push |
| 失敗の通知 | LogRelay | LogRelay |

給料日の朝は、まだ給料が銀行の値に入っていない見込みがある。
そのため、更新では給料日の表を作らない。
今と同じく、給料日の表は12時の定時の実行が作る。

push の枠は、LINE の `GET /v2/bot/message/quota/consumption` の `totalUsage` で今月の使用数を取って確かめる。
この API と項目名は公式の文書で確かめた。
純粋な関数 `refresh_allowed` は、使用数、月の上限200、現在時刻を受け取る。
使用数に、今月の残りの定時の回数と今回の1通を足し、200以下なら許す。
使用数を取れなかったときは、取り直さずにその旨を返す。

### 9. 実行ユーザー
定時の実行と受け口のサーバーを、どちらも riku で動かす。
保存ファイル、ロックのファイル、cookies.pkl、ログの持ち主を riku にそろえる。
cloudflared だけは、公式の手順どおり root のサービスとして動かす。
cloudflared は保存ファイルに触れないため、持ち主をそろえなくてよい。

移す手順は、閣下の手作業の一覧の「定時の実行を riku へ移す」に置く。
移す前に、root の持ち物がリポジトリに残っていないかを確かめ、あれば riku に直す。

### 10. 切り替え
Notion の表を写す処理は `import_notion.py` に置き、第2段で足す。
写す元は month-page-id.json の page_id が指す表とし、月は引数で渡す。
そのため、切り替えが給料日を越えても、その時点の今月の表を写せる。

写す処理は次のことを行う。
1. Notion の表の行を、名前で9行の key に結び付ける
2. 貯金の行が無ければ、SAVINGS の値か0で作る。今月の表は 給料日の表の修正([#27](https://github.com/RRRRRRR-777/ParseMoneyForward/pull/27))より前に作られ、貯金の行が無い見込みが高い
3. 9行に当たらない名前があれば止まり、その名前を示す
4. 5の決まりで符号を決め、食い違いがあれば止まる
5. 9行、各行の符号、Notion の合計、写した後の合計を表示する
6. 保存先に同じ月の表があれば止まる。`--replace` を付けたときだけ置き換える
7. `--month` の月が Notion の表の題の月と違えば止まる

7は打ち間違えを防ぐ。

切り替えの前の月は、`--past` を付けて写す。
その月の Notion の表は month-page-id.json に無いため、親ページ `NOTION_PAGE_ID` の子のデータベースから探す。
題に年が無いので、作成日時に1か月を足した月が `--month` と同じものを選ぶ。
当たる表が1つでなければ止まる。
過去の表は見るだけなので、Notion の値をそのまま写す。
貯金の行が無ければ0で補い、来月の支払いの符号が今月の支払いと逆でも止めない。
`--month` が保存先の最も新しい月より前でなければ止まる。今月の表が入れ替わるのを防ぐためである。

```sh
PYTHONPATH=src .venv/bin/python -m parsemoneyforward.import_notion --month 2026-11 --past
```
たとえば `2027-01` と打つと、12/25 に作るはずの1月度の表が既にあるものとして扱われ、作られない。

第2段では、試しに写して LINE での表示と入力を確かめる。
この間、定時の実行はまだ Notion を読むので、LINE で直した値は定時の通知に効かない。
第3段を出した直後に `--replace` を付けて写し直し、これを本番の1回とする。
写す前に閣下が Notion の来月の支払いを直すと、その次の定時の通知から値が変わる。
第3段より前は、定時の実行がまだ Notion を読むためで、正しい値に近づく変化になる。

| 日付 | 作業 |
|---|---|
| 今から | 定時の実行を riku へ移す、第1段 |
| 第1段の確認の後 | 第2段、試しに写す |
| 第2段の確認の後 | 第3段、本番の写し |
| 第3段の後 | 給料日まで定時の実行を見届ける |
| 12/25 12時 | 1月度の表が作られる |
| 給料日の後 | 第4段、第5段 |

12/23 の21時の実行までに第3段を出せなければ、給料日の後に回す。
第1段と第2段は main.py に触れないため、そのまま今の動きで 12/25 を迎える。
その場合、12/25 に Notion で1月度の表が今までどおり作られる。
給料日の後に第3段を出し、写す月を `2027-01` にする。

### 11. リッチメニュー
LINE Official Account Manager で作るメニューは postback を使えない見込みのため、Messaging API で登録する。
文字のメッセージで送る方式にすると、金額の入力待ちの文字と混ざる。

画像は幅2500、高さ843の PNG とし、横に3つに分ける。
公式の条件は、幅800〜2500、高さ250以上、幅と高さの比1.45以上、1MB 以下で、これを満たす。
登録の4つの API の URL も公式の文書で確かめた。
左から「今月」「最新」「過去」とする。
画像は Mac で、開発用の依存だけに Pillow を足した `scripts/make_richmenu_image.py` で作る。
文字はヒラギノ角ゴシックで描く。
作った画像は `deploy/richmenu.png` に置き、1MB 以下であることを確かめる。
メニューの定義は `deploy/richmenu.json` に置く。

```json
{
  "size": {"width": 2500, "height": 843},
  "selected": true,
  "name": "parsemoneyforward",
  "chatBarText": "メニュー",
  "areas": [
    {"bounds": {"x": 0, "y": 0, "width": 833, "height": 843},
     "action": {"type": "postback", "data": "a=table", "displayText": "今月"}},
    {"bounds": {"x": 833, "y": 0, "width": 834, "height": 843},
     "action": {"type": "postback", "data": "a=refresh", "displayText": "最新"}},
    {"bounds": {"x": 1667, "y": 0, "width": 833, "height": 843},
     "action": {"type": "postback", "data": "a=months", "displayText": "過去"}}
  ]
}
```

第2段で3つとも登録する。
第4段までの間、更新を押すと「まだ使えない」と返す。
登録の手順は閣下の手作業の一覧に置く。

### 12. 自動テスト
新しいテストは `tests/` に置き、`pytest` で動かす。
保存先は一時ディレクトリの SQLite にし、LINE と Notion の API は呼ばない。

| ファイル | 確かめること |
|---|---|
| `test_signature.py` | 正しい署名、1文字違い、ヘッダー無し、空のイベント |
| `test_sender.py` | 閣下以外、グループ、署名不一致で何もしない |
| `test_store.py` | 月の一意、トランザクション、今月の表、古いイベントの削除 |
| `test_monthly_balance.py` | 給料日の表。今の10件を置き換える |
| `test_flex.py` | 9行、30KB、data 300文字、過去の月に「直す」が無い |
| `test_input.py` | 入力、取り消し、期限、古い表、0、マイナス、全角 |
| `test_months.py` | 12か月と「前へ」、13個以内 |
| `test_refresh.py` | 実行中、ロックの受け渡し、枠、給料日に作らない |
| `test_joblock.py` | 2つのプロセスで同時に取れない、待って取れる |
| `test_import_notion.py` | 名前の結び付け、貯金の補い、符号の食い違い |
| `test_notification.py` | 月初の残高を保存先から読む、文面が今と同じ |
| `test_no_notion.py` | 第5段の後、src に Notion の URL が無い |

今の `test_monthly_balance.py` の10件は次のように置き換える。

| 今のテスト | 置き換え後 |
|---|---|
| second_run_on_payday | 同じ日の2回目は作らない |
| created_on_is_saved | 作った月の表がある |
| created_on_is_yesterday | 前の月の表があっても作る |
| created_on_is_missing | 表が無くても .env で作る |
| next_payment_is_zero | 同じ |
| savings_row_and_sum | 貯金を引き継ぎ合計に入る |
| savings_defaults_to_zero | 前の表も SAVINGS も無ければ0 |
| card_number_none | 同じ |
| failed_read_creates_nothing | 同じ |
| failed_page_creation_is_retried | 書き込み失敗で何も残らない |

置き換えに加えて、`test_monthly_balance.py` に次の2件を足す。
- 固定の6行すべてに、.env と違う値と0を入れた前の月の表を用意する。翌月の表で、各行の値、符号、合計が引き継がれることを確かめる
- 実際の `is_payday` を使う。土日祝で前倒しされた給料日の前日、当日、翌日と、12月から翌年1月への境目で、表を作るかと月の鍵を確かめる

要件と完了の定義に、テストを1行ずつ対応させる。

| 要件 | テスト |
|---|---|
| R-1 表を見る | test_flex の9行と下の3項目 |
| R-2 行を直す | test_input の保存と表の返信 |
| R-3 取り直す | test_refresh、test_joblock |
| R-4 給料日の表 | test_monthly_balance |
| R-5 過去の月 | test_months、test_flex の過去の月 |
| R-6 定時の通知 | test_notification |
| R-7 Notion | test_no_notion |
| 完了: 表が返る | test_flex、test_input の表の返信 |
| 完了: 直して保存 | test_input |
| 完了: 給料日の表 | test_monthly_balance |
| 完了: 更新と同時実行 | test_refresh、test_joblock |
| 完了: 閣下以外と署名 | test_signature、test_sender |
| 完了: Notion が無い | test_no_notion |
| 完了: 全テストが通る | `pytest` の全件 |

更新が数分後に届くことと、「検証」が通ることは、自動テストでは確かめない。
第1段と第4段の後に、閣下が LINE で1回ずつ確かめる。

### 13. 閣下の手作業
#### 第1段の前: 定時の実行を riku へ移す
行の在りかと、root の持ち物を確かめる。

```sh
sudo crontab -l | grep -n ParseMoneyforward
sudo grep -rn ParseMoneyforward /etc/crontab /etc/cron.d
ls -l /scripts/ParseMoneyforward.sh
find /home/riku/RRRRRRR777/ParseMoneyForward -path '*/.git' -prune -o ! -user riku -print
```

最後のコマンドで出たものは riku に直す。

```sh
sudo chown -R riku:riku <出たパス>
```

riku で1回手で動かし、LINE に通知が届くことを確かめる。
これで push を1通使う。

```sh
sh /scripts/ParseMoneyforward.sh; tail -n 20 /home/riku/RRRRRRR777/ParseMoneyForward/job.log
```

root の行を先に消し、そのあと riku に同じ行を足す。
逆の順にすると、間に2回動く。

```sh
sudo crontab -e
crontab -e
```

足す行は `0 12,21 * * * sh /scripts/ParseMoneyforward.sh` とする。
次の定時の後に job.log の時刻と LINE の通知を確かめる。

#### 第1段: Tunnel と受け口
1. LINE Developers のチャネル基本設定からチャネルシークレットを写し、Pi の .env に `LINE_CHANNEL_SECRET=` で足す
2. Pi で次を実行する

```sh
.venv/bin/python --version
.venv/bin/python -c "import parsemoneyforward; print(parsemoneyforward.__file__)"
ss -ltn | grep 8787
curl -L -o /tmp/cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64.deb
sudo dpkg -i /tmp/cloudflared.deb
cloudflared tunnel login
cloudflared tunnel create parsemoneyforward
cloudflared tunnel route dns parsemoneyforward mf-line.rrrrrrr777.com
```

3. `cloudflared tunnel login` が出す URL を Mac のブラウザで開き、rrrrrrr777.com を選ぶ。Zero Trust の登録を求められたら Free で登録する
4. 設定を置き、サービスにする

```sh
sudo mkdir -p /etc/cloudflared
TUNNEL_UUID=$(cloudflared tunnel list | awk '$2=="parsemoneyforward"{print $1}')
echo $TUNNEL_UUID
sudo cp ~/.cloudflared/$TUNNEL_UUID.json /etc/cloudflared/
sed "s/<TUNNEL_UUID>/$TUNNEL_UUID/g" deploy/cloudflared-config.yml > /tmp/config.yml
sudo cp /tmp/config.yml /etc/cloudflared/config.yml
sudo cloudflared service install
sudo cp deploy/parsemoneyforward-webhook.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now parsemoneyforward-webhook
```

5. LINE Developers の Messaging API 設定で、Webhook URL に `https://mf-line.rrrrrrr777.com/line/webhook` を入れ、「検証」を押して成功を確かめ、Webhook の利用をオンにする
6. LINE Official Account Manager の応答設定で、応答メッセージをオフにする

#### 第2段: 試しに写す、リッチメニュー
1. Pi で試しに写す。月は Notion の表の題に合わせる

```sh
.venv/bin/python -m parsemoneyforward.import_notion --month 2026-12
```

2. 表示された符号と合計を確かめる。来月の支払いで止まったら、Notion の値を直してやり直す
3. Mac で画像を作り、PR に入れる

```sh
rye run python scripts/make_richmenu_image.py
```

4. Pi でリッチメニューを登録する

```sh
TOKEN=$(grep '^LINE_ACCESS_PARSE_MONEY_FORWORD_TOKEN=' .env | cut -d= -f2-)
curl -s -X POST https://api.line.me/v2/bot/richmenu/validate -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d @deploy/richmenu.json
curl -s -X POST https://api.line.me/v2/bot/richmenu -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d @deploy/richmenu.json
RICH_MENU_ID=<返った richMenuId>
curl -s -X POST https://api-data.line.me/v2/bot/richmenu/$RICH_MENU_ID/content -H "Authorization: Bearer $TOKEN" -H 'Content-Type: image/png' --data-binary @deploy/richmenu.png
curl -s -X POST https://api.line.me/v2/bot/user/all/richmenu/$RICH_MENU_ID -H "Authorization: Bearer $TOKEN"
```

戻すときは既定のメニューを外す。

```sh
curl -s -X DELETE https://api.line.me/v2/bot/user/all/richmenu -H "Authorization: Bearer $TOKEN"
```

#### 第3段: 本番の写し
1. スクリプトの `python` の行の前に `export PYTHONPATH=/home/riku/RRRRRRR777/ParseMoneyForward/src` を足す。`sudo nano /scripts/ParseMoneyforward.sh` で開く
2. 21時の実行が終わったことを job.log で確かめてから出す
3. 出した直後に写し直す

```sh
.venv/bin/python -m parsemoneyforward.import_notion --month 2026-12 --replace
```

4. LINE で「今月」を押し、Notion と同じ値かを確かめる
5. 次の12時の通知のラッキーマネーが、前日と同じ考え方の値かを確かめる

#### 第4段: 更新
1. 出した後に LINE で「最新」を押し、数分後に通知が届くことを確かめる
2. 続けて2回押し、2回目に「実行中」と返ることを確かめる

#### 第5段: 片付け
1. Pi の .env から `NOTION_KEY` と `NOTION_PAGE_ID` を消す
2. Notion の表はそのまま残す

### 14. レビューで直さなかった指摘
2026-12-05 に4つの観点でレビューした。
直したのは、頻度×影響が20以上か、頻度1以上で影響8以上の指摘だけとした。
頻度は0〜10、影響は1〜10で、示された条件を確かめて付け直した。

| 指摘 | 頻度 | 影響 |
|---|---|---|
| 給料日の後に戻すとき month-page-id.json も直す | 1 | 6 |
| 更新が固まると定時の実行も止まり続ける | 2 | 7 |
| 手で打つコマンドに PYTHONPATH が無い | 3 | 4 |
| 入力待ちの間に月が替わると前の月を直せる | 1 | 3 |
| 第3段を延ばすと試しの12月度が残る | 2 | 4 |
| 枠の確認がロックの前にある | 1 | 3 |
| 7日より古い署名付きのイベントの再送が通る | 0 | 4 |
| リッチメニュー登録の curl でトークンが見える | 0 | 8 |
| 失敗や境目のテストの追加4件 | 1〜3 | 4〜6 |

2行目は、第4段の前に更新の時間の上限を決めて扱う。
8行目は、Pi に閣下以外のユーザーがいないため頻度を0とした。
