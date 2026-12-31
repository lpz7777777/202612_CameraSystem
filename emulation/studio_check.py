"""Replay Studio on the 700D model. Check menu geometry and feedback, not image quality."""
import time


def rgb(frame, x, y):
    p = 3*(720*y+x)
    return frame[p:p+3]


def require(test, name):
    if not test:
        raise RuntimeError("请检查仿真截图  " + name)


def test_studio(key, snap):
    time.sleep(2.2)
    home = snap("01-dashboard")
    accent = rgb(home, 27, 33)
    require(accent[0]>150 and accent[1]>135 and accent[2]<85, "仪表")
    key("delete", 1.3)
    snap("02-warning")
    key("right", 1.1)
    quick = snap("03-quick")
    require(rgb(quick, 20, 75)==accent, "快捷页")
    key("spc")
    film = snap("04-film")
    require(quick != film and rgb(film, 76, 84)==accent, "胶片页")
    for i in range(8):
        if i:
            key("down")
        key("spc", 1.35)
        active = snap(f"05-recipe-{i+1}")
        y = 84+i*43
        require(rgb(active, 20, y)==accent and max(rgb(active, 76, y))<30,
                f"配方 {i+1} 未确认")
    print("八款配方依次得到模拟机身参数确认。",flush=True)
    key("delete", 2.8)
    applied = snap("06-applied")
    require(applied[2160*420:]!=home[2160*420:], "仪表配方名称")
    key("delete", 1.1)
    key("spc")
    key("down")
    snap("07-restore")
    key("spc", 1.6)
    snap("08-restored")
    key("delete", 2.8)
    restored = snap("09-dashboard")
    require(restored[2160*420:2160*463]==home[2160*420:2160*463], "恢复原设置")
    return check_other_pages(key,snap)


def check_tools(key, snap, s9=False):
    """From Quick, open the calculator and verify the ND result changes."""
    if s9:
        # Quick row 7 now opens the dashboard picker. Tools remains the tab
        # after Film. Give the first host-dialog transition time to finish.
        key("right", 0.95)
        snap("12-film-on-way-to-tools")
        key("right")
    else:
        for _ in range(3):
            key("up")
        key("spc")
    tools = snap("12-tools")
    key("spc")
    key("up")
    snap("13-edit")
    key("spc")
    changed = snap("14-changed")
    require(tools[2160*151:2160*188]!=changed[2160*151:2160*188],"减光镜计算")


def check_other_pages(key, snap, s9=False):
    key("delete", 1.1)
    key("down")
    key("spc")
    snap("10-interval")
    key("q")
    snap("11-submenu")
    key("q")
    key("delete", 1)
    key("delete", 1)
    check_tools(key, snap, s9=s9)
    for tab in ("expo","overlay","movie","shoot","focus","display","prefs"):
        key("right")
        prefs = snap("15-"+tab)
    key("spc")
    english = snap("16-english")
    key("spc")
    chinese = snap("17-chinese")
    section = slice(2160*63,2160*405)
    require(prefs[section]==chinese[section] and prefs[section]!=english[section],"语言切换")
    key("right")
    snap("18-modules")
    print("已确认待机、配方切换与恢复、计算器联动和语言切换。请结合截图检查各页文字。")
    return 0
