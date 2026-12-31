"""Regression checks for the S5 film browser on a disposable, emulated 700D."""
import time

from s4_check import BAND, CATEGORIES, ROWS, applied_rows, check_lv, crop, selected_row
from studio_check import check_other_pages, require, rgb
from s8_detect import home_accent


def header(frame):
    return crop(frame, 0, 0, 720, 55)


def active_tab(frame, accent):
    # The normal ML strip underlines just one tab. Its pitch depends on the
    # number of visible tabs, which may change when a recipe is applied.
    pixels = [x for x in range(185, 720) if rgb(frame, x, 50) == accent]
    require(len(pixels) == 27 and pixels[-1] - pixels[0] == 26, "公共菜单栏选中标记")
    return pixels[13]


def tab_identity(frame, accent):
    # Opening a menu can reveal an extra ML tab on the far right. Compare
    # the title and active icon in their own coordinates after that reflow.
    x = active_tab(frame, accent)
    return crop(frame, 0, 0, 180, 55), crop(frame, x - 13, 0, x + 14, 55)


def heading(frame):
    return crop(frame, 23, 56, 450, 95)


def center(frame):
    return crop(frame, 310, 128, 404, 250)


def check_markers(frame, accent, category, index, count):
    categories = [i for i in range(5) if rgb(frame, 65 + 86 * i, 89) == accent]
    require(categories == [category], f"分类标记应位于第 {category + 1} 栏")
    origin = 360 - 19 * (count - 1) // 2
    stocks = [i for i in range(count) if rgb(frame, origin + 19 * i, 307) == accent]
    require(stocks == [index], f"胶卷位置标记应位于第 {index + 1} 项")


def check_tabs(key, snap, initial, quick, accent, label, listing=False):
    """Each direction must move exactly one tab, then return without losing position."""
    film = active_tab(initial, accent)
    if listing:
        # Include the accent, ribbon and text, but exclude the bottom help line.
        def selection(frame):
            row = selected_row(frame, accent)
            return row, crop(frame, 3, ROWS[row] - 22, 700, ROWS[row] + 22)
    else:
        def selection(frame):
            return heading(frame), center(frame), crop(frame, 200, 304, 520, 311)

    for outbound, inbound, direction in (("left", "right", -1), ("right", "left", 1)):
        key(outbound)
        adjacent = snap(f"04-{label}-{outbound}-out")
        displacement = direction * (active_tab(adjacent, accent) - film)
        require(24 <= displacement <= 43,
                f"{label} 的 {outbound} 应只切换一个栏目")
        if direction == -1:
            require(tab_identity(adjacent, accent) == tab_identity(quick, accent),
                    f"{label} 左侧应为快捷页")
        key(inbound)
        back = snap(f"04-{label}-{outbound}-back")
        require(tab_identity(back, accent) == tab_identity(initial, accent), f"{label} 返回胶片栏")
        require(selection(back) == selection(initial), f"{label} 切回后选择或分类发生变化")


def check_gallery(key, snap, accent, quick):
    artwork = {}
    for stock in (*range(1, 11), 0):
        if artwork:
            key("bracket_right")
        frame = snap(f"04-all-{stock:02d}")
        if not artwork:
            film_bar = tab_identity(frame, accent)
            all_tab = heading(frame)
        require(tab_identity(frame, accent) == film_bar and heading(frame) == all_tab,
                f"转动主拨轮时离开了全部胶卷，第 {stock} 项")
        image = center(frame)
        if stock:
            tones = set(zip(image[::3], image[1::3], image[2::3]))
            require(len(tones) >= 8, f"胶卷 {stock} 的中央图缺少颜色层次")
        require(image not in artwork.values(), f"胶卷 {stock} 未切换或出现重复图")
        artwork[stock] = image
        check_markers(frame, accent, 0, len(artwork) - 1, 11)

    def expect(name, stock):
        frame = snap("04-" + name)
        require(tab_identity(frame, accent) == film_bar and center(frame) == artwork[stock],
                f"{name} 应显示胶片栏第 {stock} 项")
        return frame

    key("bracket_right")
    expect("wrap-to-first", 1)
    key("bracket_left")
    expect("wrap-to-restore", 0)
    key("bracket_right")
    expect("dial-to-first", 1)

    categories = [all_tab]
    for category_index, (category, members) in enumerate(CATEGORIES, 1):
        key("down")
        initial = expect(category + "-first", members[0])
        check_markers(initial, accent, category_index, 0, len(members))
        require(heading(initial) not in categories, "类别栏未切换 " + category)
        categories.append(heading(initial))
        for i, stock in enumerate(members[1:], 1):
            key("bracket_right")
            item = expect(f"{category}-{stock:02d}", stock)
            check_markers(item, accent, category_index, i, len(members))
            require(heading(item) == categories[-1], f"{category} 拨轮不应更改分类")
        key("bracket_right")
        expect(category + "-wrap", members[0])
        key("bracket_left")
        last = expect(category + "-back", members[-1])
        if category == "color":
            # Nondefault category + nonfirst roll ensures a reset cannot pass.
            check_tabs(key, snap, last, quick, accent, "gallery")

    key("down")
    expect("all-again", 1)
    key("up")
    cinema = expect("up-to-cinema", 9)
    key("q")
    listing = snap("04-filter-to-list")
    require(header(listing) == header(cinema), "图库和列表必须使用相同公共顶栏")
    require(not applied_rows(listing, accent), "浏览或切换视图不应应用配方")
    row = selected_row(listing, accent)
    key("bracket_left")
    prior = snap("04-list-dial-back")
    require(selected_row(prior, accent) == row - 1, "主拨轮向前浏览列表")
    check_tabs(key, snap, prior, quick, accent, "list", listing=True)
    for k, expected in (("up", row - 2), ("down", row - 1), ("bracket_right", row)):
        key(k)
        item = snap("04-list-" + k)
        require(selected_row(item, accent) == expected and not applied_rows(item, accent),
                f"列表按键 {k} 只能移动光标")
    key("q")
    back = expect("list-to-all-09", 9)
    require(heading(back) == all_tab, "Q 返回应显示全部分类并保留第九项")
    key("down")
    expect("color-again", 1)
    key("up")
    expect("all-first", 1)
    key("m")
    require(tab_identity(snap("04-menu-quick"), accent) == tab_identity(quick, accent),
            "图库 MENU 应返回快捷页")
    key("spc")
    expect("reopen", 1)
    print("公共顶栏、双向跨栏目返回、分类、胶卷和列表拨轮、Q 与 MENU 均通过。", flush=True)
    return artwork


def check_recipes(key, snap, accent, artwork):
    for stock in range(1, 11):
        if stock > 1:
            key("bracket_right")
        gallery = snap(f"05-gallery-{stock:02d}")
        require(center(gallery) == artwork[stock], f"图库第 {stock} 项")
        key("q")
        listing = snap(f"05-list-{stock:02d}")
        row = selected_row(listing, accent)
        require(row == min(stock - 1, 5), f"列表第 {stock} 项滚动位置")
        require(row not in applied_rows(listing, accent), f"仅切换视图不应应用配方 {stock}")

        # Alternate SET in the gallery and in the six-row list.
        if stock % 2:
            key("q")
        key("spc", 1.35)
        if stock % 2:
            snap(f"06-kept-{stock:02d}")
            key("q")
        active = snap(f"06-recipe-{stock:02d}")
        require(selected_row(active, accent) == row and applied_rows(active, accent) == [row],
                f"模拟机身未确认配方 {stock}，或出现重复标记")
        key("q")
    print("图库与列表交替确认，模拟机身已回读十个配方的设置。", flush=True)


def test_s5(key, snap, s9=False):
    time.sleep(2)
    home = snap("01-dashboard")
    accent = home_accent(home)
    require(accent[0] > 150 and accent[1] > 135 and accent[2] < 85, "待机仪表")
    for i, control in enumerate(("bracket_left", "bracket_right", "shift",
                                 "bracket_right", "bracket_left")):
        key(control, 0.08)
        for j in range(3):
            f = snap(f"01-control-{i}-{j}")
            require(home_accent(f) == accent, "拨轮或半按闪回佳能")
    key("delete", 1.3)
    snap("02-warning")
    key("right", 1.1)
    quick = snap("03-quick")
    require(rgb(quick, 20, 75) == accent, "快捷页")
    key("spc", 0.85)
    artwork = check_gallery(key, snap, accent, quick)
    check_recipes(key, snap, accent, artwork)
    key("delete", 2.5)
    applied = snap("07-applied")
    require(applied[BAND] != home[BAND], "已选配方")
    key("delete", 1.2)
    key("spc")
    key("bracket_right")
    require(center(snap("08-restore")) == artwork[0], "末项恢复原设置")
    key("spc", 1.55)
    snap("08-restored")
    key("delete", 2.3)
    require(snap("09-dashboard")[BAND] == home[BAND], "恢复原设置")
    check_lv(key, snap, accent, home, applied)
    return check_other_pages(key, snap, s9=s9)
