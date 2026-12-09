from vtuber.windows import ledges_from_rects


def test_single_window_top_edge_is_a_ledge():
    # (left, top, right, bottom)。手前から順に並んでいる
    assert ledges_from_rects([(100, 300, 600, 700)], min_top=200) == [(100, 600, 300)]


def test_ledge_hidden_by_front_window_is_cut():
    front = (300, 100, 500, 400)  # 手前のウィンドウが、後ろのウィンドウの上辺の真ん中を隠している
    back = (100, 300, 700, 700)
    assert ledges_from_rects([front, back], min_top=50) == [(300, 500, 100), (100, 300, 300), (500, 700, 300)]


def test_window_too_high_is_skipped():
    # 上辺が画面の上すぎると、立った頭が画面からはみ出すので乗らない（最大化したウィンドウなど）
    assert ledges_from_rects([(0, 0, 1360, 728)], min_top=200) == []


def test_tiny_pieces_are_dropped():
    front = (110, 100, 590, 400)
    back = (100, 300, 600, 700)
    assert (100, 110, 300) not in ledges_from_rects([front, back], min_top=50)
