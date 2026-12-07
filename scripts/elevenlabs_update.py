"""おさそい電話(ElevenLabs のエージェント)のプロンプトを agent/prompt.md に入れ替える。

  ELEVENLABS_API_KEY=... python3 scripts/elevenlabs_update.py

- いま入っているプロンプトと同じなら、何もしない。
- 入れ替えたあと、もう一度読み出して、同じ内容になったことを確かめる。
- ELEVENLABS_API_KEY がないときは、何もせずに終わる(手元で試すとき用)。
エージェントのIDは ELEVENLABS_AGENT_ID で変えられる。
"""
import json
import os
import pathlib
import sys
import urllib.request

BASE = pathlib.Path(__file__).resolve().parent.parent
AGENT_ID = os.environ.get("ELEVENLABS_AGENT_ID", "agent_3301m8nqhpf3e0eb1y892b9pf3ts")
URL = f"https://api.elevenlabs.io/v1/convai/agents/{AGENT_ID}"


def call(method, body=None):
    req = urllib.request.Request(URL, method=method, headers={
        "xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
        data=json.dumps(body).encode("utf-8") if body is not None else None)
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)


def live_prompt():
    return call("GET")["conversation_config"]["agent"]["prompt"]["prompt"]


def main():
    if not os.environ.get("ELEVENLABS_API_KEY"):
        print("ELEVENLABS_API_KEY がないので、エージェントの更新はしない")
        return
    new = (BASE / "agent" / "prompt.md").read_text(encoding="utf-8")
    if live_prompt() == new:
        print("エージェントのプロンプトは最新のまま")
        return
    call("PATCH", {"conversation_config": {"agent": {"prompt": {"prompt": new}}}})
    if live_prompt() != new:
        sys.exit("エージェントのプロンプトを入れ替えたが、読み出した内容が一致しない")
    print(f"エージェントのプロンプトを入れ替えた({len(new)}文字)")


if __name__ == "__main__":
    main()
