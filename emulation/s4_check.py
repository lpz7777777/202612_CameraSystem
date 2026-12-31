"""S4 production binary, disposable virtual 700D. Compare UI pixels and camera feedback."""
import time

from studio_check import check_other_pages, require, rgb


CATEGORIES = (
    ("color", (1, 2, 3, 4, 6, 7)),
    ("slide", (5, 8)),
    ("bw", (10,)),
    ("cinema", (9,)),
)
ROWS = tuple(89 + i * 58 for i in range(6))
BAND = slice(2160 * 420, 2160 * 463)


def crop(frame, x0, y0, x1, y1):
    return b"".join(frame[2160*y + x0*3:2160*y + x1*3] for y in range(y0, y1))


def center(frame):
    # Inside the selected roll. Exclude the captions, adjacent rolls and state badges.
    return crop(frame, 310, 104, 404, 229)


def heading(frame):
    # Category strip only. Clock and battery in the title bar are dynamic.
    return crop(frame, 140, 35, 580, 65)


def selected_row(frame, accent):
    rows = [i for i, y in enumerate(ROWS) if rgb(frame, 7, y) == accent]
    require(len(rows) == 1, f"六行列表应有一个光标，实际为 {rows}")
    return rows[0]


def applied_rows(frame, accent):
    return [i for i, y in enumerate(ROWS) if rgb(frame, 194, y) == accent]


def check_gallery(key, snap, accent):
    # Collect images before changing any settings. This also establishes a
    # reference for each stock when it appears later inside a filtered set.
    artwork = {}
    headers = {}
    for stock in (*range(1, 11), 0):
        if artwork:
            key("right" if stock % 2 else "bracket_right")
        frame = snap(f"04-all-{stock:02d}")
        image = center(frame)
        if stock:
            tones = set(zip(image[::3], image[1::3], image[2::3]))
            require(len(tones) >= 8, f"胶卷 {stock} 中央图缺少颜色层次")
        require(image not in artwork.values(), f"胶卷 {stock} 未切换或出现重复图")
        artwork[stock] = image
        headers[stock] = heading(frame)

    def expect(name, stock):
        frame = snap("04-" + name)
        require(center(frame) == artwork[stock], f"{name} 应显示第 {stock} 项")
        return frame

    key("right")
    expect("wrap-to-first", 1)
    key("bracket_left")
    expect("wrap-to-restore", 0)
    key("bracket_right")
    expect("dial-to-first", 1)

    tabs = [headers[1]]
    for category, members in CATEGORIES:
        key("down")
        initial = expect(category + "-first", members[0])
        require(heading(initial) not in tabs, "类别栏未切换 " + category)
        tabs.append(heading(initial))
        for i, stock in enumerate(members[1:], 1):
            key("bracket_right" if i % 2 else "right")
            expect(f"{category}-{stock:02d}", stock)
        key("right")
        expect(category + "-wrap", members[0])
        key("left")
        expect(category + "-back", members[-1])

    key("down")
    expect("all-again", 1)
    key("up")
    expect("up-to-cinema", 9)
    key("q")
    listing = snap("04-filter-to-list")
    row = selected_row(listing, accent)
    require(not applied_rows(listing, accent), "浏览分类不应应用任何配方")
    key("up")
    prior = snap("04-list-up")
    require(selected_row(prior, accent) == row - 1, "列表向上移动一行")
    key("q")
    eighth = expect("list-to-all-08", 8)
    require(heading(eighth) == headers[8], "从列表返回时应保留选择并显示全部")
    key("down")
    expect("color-again", 1)
    key("up")
    expect("all-first", 1)

    # The horizontal keys retain their original tab behavior in list view.
    key("q")
    first = snap("04-list-first")
    require(selected_row(first, accent) == 0, "列表首项")
    key("right")
    other = snap("04-adjacent-tab")
    require(heading(other) != heading(first), "列表右键应切换主菜单页")
    key("left")
    require(selected_row(snap("04-return-to-list"), accent) == 0, "列表左键返回胶片")
    key("down")
    require(selected_row(snap("04-list-next"), accent) == 1, "列表下键应选择第二款")
    key("up")
    key("q")
    expect("back-to-gallery", 1)
    key("m")
    quick = snap("04-menu-quick")
    require(rgb(quick, 20, 75) == accent, "图库 MENU 应返回快捷页")
    key("spc")
    expect("reopen", 1)
    print("十款胶卷、恢复卡、分类顺序与循环、拨轮、Q 切换和 MENU 返回均已确认。", flush=True)
    return artwork


def check_recipes(key, snap, accent, artwork):
    for stock in range(1, 11):
        if stock > 1:
            key("right" if stock % 2 else "bracket_right")
        gallery = snap(f"05-gallery-{stock:02d}")
        require(center(gallery) == artwork[stock], f"图库第 {stock} 项")
        key("q")
        listing = snap(f"05-list-{stock:02d}")
        row = selected_row(listing, accent)
        require(row == min(stock - 1, 5), f"列表第 {stock} 项滚动位置")
        require(row not in applied_rows(listing, accent), f"仅切换视图不应应用配方 {stock}")

        # Alternate SET in the full-screen gallery and in the six-row list.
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


def check_lv(key, snap, accent, home, applied):
    key("l", 2.1)
    snap("09-live")
    key("bracket_left", 0.7)
    require(rgb(snap("09-normal"), 60, 55) != accent, "普通拨轮不应选片")
    key("spc-bracket_right", 1.45)
    gold = snap("09-gold")
    require(rgb(gold, 60, 55) == accent, "SET 与主拨轮组合键")
    key("bracket_right", 1.25)
    portra = snap("09-portra")
    top = slice(2160 * 52, 2160 * 94)
    require(rgb(portra, 60, 55) == accent and portra[top] != gold[top], "预览下一款")
    key("m", 1.6)
    require(rgb(snap("09-cancel"), 60, 55) != accent, "取消预览")
    key("l", 2.2)
    require(snap("09-undone")[BAND] == home[BAND], "取消后应回到原配方")
    key("l", 2.2)
    key("spc-bracket_left", 1.5)
    tri = snap("09-trix")
    require(rgb(tri, 60, 55) == accent and tri[top] != gold[top], "反向选片")
    key("spc", 1.2)
    require(rgb(snap("09-kept"), 60, 55) != accent, "确认后释放拨轮")
    key("l", 2.2)
    require(snap("09-confirmed")[BAND] == applied[BAND], "仪表应显示同款胶片")
    print("实时取景中普通拨轮、前后选片、取消和保留均通过。", flush=True)


def test_s4(key, snap):
    time.sleep(2)
    home = snap("01-dashboard")
    accent = rgb(home, 27, 33)
    require(accent[0] > 150 and accent[1] > 135 and accent[2] < 85, "待机仪表")
    for i, control in enumerate(("bracket_left", "bracket_right", "shift",
                                 "bracket_right", "bracket_left")):
        key(control, 0.08)
        for j in range(3):
            f = snap(f"01-control-{i}-{j}")
            require(rgb(f, 27, 33) == accent and rgb(f, 28, 438) == accent, "拨轮或半按闪回佳能")
    key("delete", 1.3)
    snap("02-warning")
    key("right", 1.1)
    quick = snap("03-quick")
    require(rgb(quick, 20, 75) == accent, "快捷页")
    key("spc", 0.85)
    artwork = check_gallery(key, snap, accent)
    check_recipes(key, snap, accent, artwork)
    key("delete", 2.5)
    applied = snap("07-applied")
    require(applied[BAND] != home[BAND], "已选配方")
    key("delete", 1.2)
    key("spc")
    key("right")
    require(center(snap("08-restore")) == artwork[0], "末项恢复原设置")
    key("spc", 1.55)
    snap("08-restored")
    key("delete", 2.3)
    require(snap("09-dashboard")[BAND] == home[BAND], "恢复原设置")
    check_lv(key, snap, accent, home, applied)
    return check_other_pages(key, snap)
