"""zz-h3-ko2en — a separate modified MiniMax H3 Director node.

Registers MiniMaxH3DirectorModified as a subclass of ComfyUI-DaSiWa-Nodes' original
class. The original mapping stays untouched, so both versions can be placed side by side.
Nothing inside the DaSiWa pack is modified and `git pull` there cannot undo this node.

The `zz-` prefix keeps this overlay after DaSiWa in the current installation's load order,
so its already-registered class can be used as the base class.
"""
from .patch import MODIFIED_TARGET, get_modified_node_class, install
from .routes import register

_patched = install()
_modified_class = get_modified_node_class()

NODE_CLASS_MAPPINGS = ({MODIFIED_TARGET: _modified_class} if _modified_class else {})
NODE_DISPLAY_NAME_MAPPINGS = ({MODIFIED_TARGET: "MiniMax H3 Director Modified"}
                              if _modified_class else {})
# Serve web/js as /extensions/zz-h3-ko2en/, which is the depth the `../../scripts/app.js`
# import in h3_ko2en.js expects. Pointing this at "./web" would put the file one level
# deeper and the import would resolve to /extensions/scripts/app.js.
WEB_DIRECTORY = "./web/js"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]


def _boot():
    routed = register()
    try:
        from . import ko2en
        engine = "deep-translator" if ko2en._engine(ko2en.config()) else "없음(번역 꺼짐)"
        enabled = ko2en.config().get("enabled", True)
    except Exception:
        engine, enabled = "확인 불가", True
    message = (f"[H3 ko2en] 수정 노드 등록={'OK' if _patched else '실패'} · "
               f"라우트={'OK' if routed else '실패'} · 번역엔진={engine} · "
               f"사용={'켜짐' if enabled else '꺼짐'}")
    try:
        print(message)
    except UnicodeEncodeError:
        print(message.encode("ascii", "backslashreplace").decode("ascii"))


_boot()
