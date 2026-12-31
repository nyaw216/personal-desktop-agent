"""Jendela Levian tanpa membuka jendela sungguhan."""

from levian.shell.app import Shell


class _Window:
    """Seperti pywebview: menutup jendela dua kali melempar error, dan jendela yang tertutup memanggil quit lagi."""

    def __init__(self, shell):
        self.shell, self.open = shell, True

    def destroy(self):
        if not self.open:
            raise KeyError("master")
        self.open = False
        self.shell.quit()


def test_quit_closes_every_window_once_even_when_a_closing_window_asks_again():
    shell = Shell(None, "http://127.0.0.1:1", "t")
    shell.windows = {view: _Window(shell) for view in ("panel", "bar", "chat")}
    shell.quit()
    shell.quit()
    assert [w.open for w in shell.windows.values()] == [False, False, False]
