import os

# main.py は import 時に LineRelay を生成するため、ダミー値を先に設定する
os.environ.setdefault("LINE_ACCESS_LOG_RELAY_TOKEN", "dummy")
os.environ.setdefault("USER_ID", "dummy")
