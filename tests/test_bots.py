import json
from unittest import mock

import pytest
from selenium import webdriver


class TestBots:
    def test_create_bot(self, active_config):
        """Create a bot."""
        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io?participant_id=1")
        assert bot

    @pytest.mark.parametrize("param_name", ["participant_id", "participantId"])
    def test_sign_up_uses_js_consent_click_and_waits_for_url_participant_id(
        self, active_config, param_name
    ):
        from selenium.webdriver.common.by import By

        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io/ad?assignment_id=a1&worker_id=w1&hit_id=h1")
        assert bot.participant_id == ""

        def make_element(on_click=None):
            el = mock.Mock()
            el.is_displayed.return_value = True
            el.is_enabled.return_value = True
            if on_click is not None:
                el.click.side_effect = on_click
            return el

        window_handles = ["ad"]
        begin = make_element(on_click=lambda: window_handles.append("popup"))
        consent = make_element()
        # Start button remains attached (is_enabled() stays True, never goes stale)
        # while the URL updates asynchronously after clicking it.
        participate = make_element()

        elements = {
            (By.CSS_SELECTOR, "button.btn-primary, button.btn-success"): begin,
            (By.ID, "consent"): consent,
            (By.CLASS_NAME, "btn-success"): participate,
        }

        urls = iter(
            [
                "http://dallinger.io/instructions",
                f"http://dallinger.io/exp?{param_name}=",
                f"http://dallinger.io/exp?{param_name}=42",
            ]
        )
        url_reads = 0

        class FakeDriver:
            def __init__(self):
                self.window_handles = window_handles
                self.switch_to = mock.Mock()
                self.get = mock.Mock()
                self.set_window_size = mock.Mock()
                self.execute_script = mock.Mock()

            def find_element(self, by, value):
                return elements[(by, value)]

            @property
            def current_url(self):
                nonlocal url_reads
                url_reads += 1
                return next(urls)

        driver = FakeDriver()
        bot.driver = driver

        assert bot.sign_up() is True
        driver.execute_script.assert_called_once_with("arguments[0].click();", consent)
        consent.click.assert_not_called()
        participate.click.assert_called_once_with()
        assert bot.participant_id == "42"
        assert url_reads == 3

    def test_sign_up_logs_url_on_timeout(self, active_config, caplog):
        from selenium.common.exceptions import TimeoutException, WebDriverException

        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io/ad?assignment_id=a1&worker_id=w1&hit_id=h1")
        driver = mock.Mock()
        driver.get.side_effect = TimeoutException("timed out")
        driver.current_url = "http://dallinger.io/stuck-page"
        bot.driver = driver

        with caplog.at_level("ERROR", logger="dallinger.bots"):
            assert bot.sign_up() is False

        assert "http://dallinger.io/stuck-page" in caplog.text

        caplog.clear()
        type(driver).current_url = mock.PropertyMock(
            side_effect=WebDriverException("window closed")
        )
        with caplog.at_level("ERROR", logger="dallinger.bots"):
            assert bot.sign_up() is False

        assert "<unavailable>" in caplog.text

    @pytest.mark.slow
    def test_bot_driver_default_is_chrome(self, active_config):
        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io?participant_id=1")
        assert isinstance(bot.driver, webdriver.Chrome)
        bot.driver.quit()

    @pytest.mark.slow
    def test_bot_using_chrome_headless(self, active_config):
        """Create a bot."""
        active_config.extend({"webdriver_type": "chrome_headless"})
        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io?participant_id=1")
        assert isinstance(bot.driver, webdriver.Chrome)
        assert bot.driver.execute_script(
            "return matchMedia('(prefers-reduced-motion: reduce)').matches"
        )
        bot.driver.quit()

    @pytest.mark.usefixtures("check_firefox")
    def test_bot_using_firefox(self, active_config):
        """Create a bot."""
        active_config.extend({"webdriver_type": "firefox"})
        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io?participant_id=1")
        assert isinstance(bot.driver, webdriver.Firefox)
        assert bot.driver.execute_script(
            "return matchMedia('(prefers-reduced-motion: reduce)').matches"
        )
        bot.driver.quit()

    @pytest.mark.usefixtures("check_chrome")
    def test_bot_using_chrome(self, active_config):
        """Create a bot."""
        active_config.extend({"webdriver_type": "chrome"})
        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io?participant_id=1")
        assert isinstance(bot.driver, webdriver.Chrome)

    @pytest.mark.usefixtures("check_webdriver")
    @pytest.mark.usefixtures("check_chrome_headless")
    def test_bot_using_webdriver_chrome_headless(self, active_config, pytestconfig):
        """Create a bot."""
        active_config.extend(
            {
                "webdriver_type": "chrome_headless",
                "webdriver_url": pytestconfig.getoption("webdriver"),
            }
        )
        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io?participant_id=1")
        assert isinstance(bot.driver, webdriver.Remote)
        assert bot.driver.capabilities["browserName"] == "chrome"
        assert bot.driver.execute_script(
            "return matchMedia('(prefers-reduced-motion: reduce)').matches"
        )
        bot.driver.quit()

    @pytest.mark.usefixtures("check_webdriver")
    @pytest.mark.usefixtures("check_firefox")
    def test_bot_using_webdriver_firefox(self, active_config, pytestconfig):
        """Create a bot."""
        active_config.extend(
            {
                "webdriver_type": "firefox",
                "webdriver_url": pytestconfig.getoption("webdriver"),
            }
        )
        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io?participant_id=1")
        assert isinstance(bot.driver, webdriver.Remote)
        assert bot.driver.capabilities["browserName"] == "firefox"

    @pytest.mark.usefixtures("check_webdriver")
    @pytest.mark.usefixtures("check_chrome")
    def test_bot_using_webdriver_chrome(self, active_config, pytestconfig):
        """Create a bot."""
        active_config.extend(
            {
                "webdriver_type": "chrome",
                "webdriver_url": pytestconfig.getoption("webdriver"),
            }
        )
        from dallinger.bots import BotBase

        bot = BotBase("http://dallinger.io?participant_id=1")
        assert isinstance(bot.driver, webdriver.Remote)
        assert bot.driver.capabilities["browserName"] == "chrome"


class TestHighPerformanceBot:
    @pytest.fixture
    def bot(self, active_config):
        from dallinger.bots import HighPerformanceBotBase

        bot = HighPerformanceBotBase(
            "https://dallinger.io/ad?assignment_id=assignment1&"
            "worker_id=worker1&participant_id=1&"
            "hit_id=hit1&recruiter=bogus"
        )
        # Override sleep and quorum subscribe for testing
        bot.stochastic_sleep = mock.Mock()
        bot.subscribe_to_quorum_channel = mock.Mock()
        return bot

    @pytest.fixture
    def req_post(self):
        with mock.patch("requests.post") as patch_post:
            yield patch_post

    @pytest.fixture
    def req_get(self):
        with mock.patch("requests.get") as patch_get:
            yield patch_get

    @pytest.fixture
    def fake_uuid(self):
        with mock.patch("uuid.uuid4") as patch_uuid4:
            patch_uuid4.return_value.hex = "fakehash"
            yield patch_uuid4

    def test_create_bot(self, bot):
        """Create a bot."""
        from dallinger.bots import HighPerformanceBotBase

        assert isinstance(bot, HighPerformanceBotBase)
        assert bot.assignment_id == "assignment1"
        assert bot.participant_id == "1"
        assert bot.hit_id == "hit1"
        assert bot.worker_id == "worker1"
        assert bot.unique_id == "worker1:assignment1"

    def test_host(self, bot):
        assert bot.host == "https://dallinger.io"

    def test_sign_up(self, bot, req_post, fake_uuid):
        mock_return = mock.Mock()
        mock_return.json.return_value = {"status": "OK", "participant": {"id": 4}}
        req_post.return_value = mock_return

        bot.sign_up()
        bot.subscribe_to_quorum_channel.assert_called_once_with()
        req_post.assert_called_once_with(
            "https://dallinger.io/participant/worker1/hit1/assignment1/debug?"
            "fingerprint_hash=fakehash&recruiter=bots:HighPerformanceBotBase"
        )
        assert bot.participant_id == 4

    def test_a_bot_subscribes_to_the_quorum_channel(self, active_config, monkeypatch):
        from dallinger.bots import HighPerformanceBotBase
        from dallinger.experiment_server import sockets

        monkeypatch.setattr(sockets, "redis_conn", mock.Mock())
        monkeypatch.setattr(sockets, "chat_backend", sockets.ChatBackend())
        monkeypatch.setattr(sockets.Channel, "start", mock.Mock())
        bot = HighPerformanceBotBase(
            "https://dallinger.io/ad?assignment_id=assignment1&"
            "worker_id=worker1&participant_id=1&hit_id=hit1"
        )

        bot.subscribe_to_quorum_channel()
        channel = sockets.chat_backend.channels["quorum"]
        channel._relay(bot, 'quorum:{"q": 2, "n": 1}')

        assert channel.clients == [bot]
        (_, event), _ = sockets.redis_conn.publish.call_args
        assert json.loads(event)["client"] == {
            "class": "dallinger.bots.HighPerformanceBotBase",
            "worker_id": "worker1",
            "participant_id": "1",
        }

    def test_sign_off(self, bot, req_post):
        value = bot.sign_off()
        req_post.assert_called_once_with(
            "https://dallinger.io/question/1",
            data={
                "question": "questionnaire",
                "number": 1,
                "response": json.dumps({"engagement": 4, "difficulty": 3}),
            },
        )
        assert value is True

    def test_complete_experiment(self, bot, req_get):
        mock_return = mock.Mock()
        mock_return.dummy = 1
        req_get.return_value = mock_return

        response = bot.complete_experiment("worker_complete")
        req_get.assert_called_once_with(
            "https://dallinger.io/worker_complete?participant_id=1"
            "&unique_id=worker1%3Aassignment1"
        )
        # returns the response object
        assert response.dummy == 1
