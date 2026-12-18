import json
import logging
import os
from datetime import datetime
from unittest import mock

import pytest

from dallinger.experiment import Experiment
from dallinger.prolific import ProlificScreenOutDenied


class TestModuleFunctions:
    @pytest.fixture
    def mod(self):
        from dallinger import recruiters

        return recruiters

    def test_for_experiment(self, mod):
        mock_exp = mock.MagicMock(spec=Experiment)
        mock_exp.recruiter = mock.sentinel.some_object
        assert mod.for_experiment(mock_exp) is mock_exp.recruiter

    def test_by_name_with_valid_name(self, mod):
        assert isinstance(mod.by_name("CLIRecruiter"), mod.CLIRecruiter)

    def test_by_name_with_valid_nickname(self, mod):
        assert isinstance(mod.by_name("bots"), mod.BotRecruiter)

    def test_by_name_with_custom_recruiter_valid_name(self, mod):
        class CustomProlificRecruiter(mod.ProlificRecruiter):
            def custom_method(self):
                return "return value"

        assert isinstance(mod.by_name("prolific"), CustomProlificRecruiter)
        with pytest.raises(AttributeError) as e:
            mod.ProlificRecruiter().custom_method()
        assert e.match("'ProlificRecruiter' object has no attribute 'custom_method'")

    def test_by_name_with_invalid_name(self, mod):
        assert mod.by_name("blah") is None

    def test_for_debug_mode(self, mod, stub_config):
        r = mod.from_config(stub_config)
        assert isinstance(r, mod.HotAirRecruiter)

    def test_class_from_config_returns_the_class_without_instantiating(
        self, mod, stub_config
    ):
        stub_config.extend({"recruiter": "bots"})
        assert mod.class_from_config(stub_config) is mod.BotRecruiter

    def test_debug_mode_does_not_construct_the_replaced_recruiter(
        self, mod, stub_config
    ):
        stub_config.extend({"recruiter": "SimulatedRecruiter"})
        with mock.patch.object(
            mod.SimulatedRecruiter, "__init__", side_effect=AssertionError("built")
        ):
            assert isinstance(mod.from_config(stub_config), mod.HotAirRecruiter)

    def test_recruiter_config_value_used_if_not_debug(self, mod, stub_config):
        stub_config.extend({"mode": "sandbox", "recruiter": "CLIRecruiter"})
        r = mod.from_config(stub_config)
        assert isinstance(r, mod.CLIRecruiter)

    def test_debug_mode_trumps_recruiter_config_value(self, mod, stub_config):
        stub_config.extend({"recruiter": "CLIRecruiter"})
        r = mod.from_config(stub_config)
        assert isinstance(r, mod.HotAirRecruiter)

    def test_bot_recruiter_trumps_debug_mode(self, mod, stub_config):
        stub_config.extend({"recruiter": "bots"})
        r = mod.from_config(stub_config)
        assert isinstance(r, mod.BotRecruiter)

    def test_missing_recruiter_raises_if_not_debug(self, mod, active_config):
        active_config.extend({"mode": "sandbox"})
        with pytest.raises(ValueError, match="No recruiter configured"):
            mod.from_config(active_config)

    @pytest.mark.parametrize(
        "name", ["mturk", "mturklarge", "MTurkRecruiter", "MTurkLargeRecruiter"]
    )
    def test_removed_mturk_recruiter_raises_clear_error(self, mod, stub_config, name):
        stub_config.extend({"mode": "sandbox", "recruiter": name})
        with pytest.raises(NotImplementedError, match="September 30, 2026"):
            mod.from_config(stub_config)
        with pytest.raises(NotImplementedError, match="September 30, 2026"):
            mod.by_name(name)

    def test_removed_mturk_recruiter_raises_in_debug_mode(self, mod, stub_config):
        stub_config.extend({"mode": "debug", "recruiter": "mturk"})
        with pytest.raises(NotImplementedError, match="September 30, 2026"):
            mod.from_config(stub_config)

    def test_removed_mturk_debug_recruiter_raises(self, mod, stub_config):
        stub_config.extend({"mode": "debug", "debug_recruiter": "mturk"})
        with pytest.raises(NotImplementedError, match="September 30, 2026"):
            mod.from_config(stub_config)

    @pytest.mark.parametrize(
        ("mode", "spec"),
        [
            ("debug", "sim: 1, mturk: 1"),
            ("sandbox", "sim: 1, mturk : 1"),
            ("live", "sim: 1, mturk: 1"),
        ],
    )
    def test_multirecruiter_rejects_later_mturk_quota_on_creation(
        self, mod, active_config, mode, spec
    ):
        active_config.extend({"mode": mode, "recruiter": "multi", "recruiters": spec})
        with pytest.raises(NotImplementedError, match="September 30, 2026"):
            mod.from_config(active_config)

    def test_multirecruiter_rejects_invalid_quota_on_creation(self, mod, active_config):
        active_config.extend(
            {"recruiter": "multi", "recruiters": "bots: 1, hotair: 1.5"}
        )
        with pytest.raises(ValueError, match="Invalid recruiter quota"):
            mod.from_config(active_config)

    def test_replay_setting_dictates_recruiter(self, mod, active_config):
        active_config.extend(
            {"replay": True, "mode": "sandbox", "recruiter": "CLIRecruiter"}
        )
        r = mod.from_config(active_config)
        assert isinstance(r, mod.HotAirRecruiter)

    def test_unknown_recruiter_name_raises(self, mod, stub_config):
        stub_config.extend({"mode": "sandbox", "recruiter": "bogus"})
        with pytest.raises(NotImplementedError):
            mod.from_config(stub_config)

    @pytest.mark.usefixtures("db_session")
    def test_run_status_check_calls_recruiters_with_their_participants(self, a, mod):
        mock_recruiter = mock.Mock(spec=mod.Recruiter)
        participant = a.participant()

        with mock.patch("dallinger.recruiters.by_name") as mock_by_name:
            mock_by_name.return_value = mock_recruiter
            mod.run_status_check()
            mock_recruiter.verify_status_of.assert_called_once_with([participant])


class TestRecruiter:
    @pytest.fixture
    def recruiter(self):
        from dallinger.recruiters import Recruiter

        return Recruiter()

    def test_open_recruitment(self, recruiter):
        with pytest.raises(NotImplementedError):
            recruiter.open_recruitment()

    def test_recruit(self, recruiter):
        with pytest.raises(NotImplementedError):
            recruiter.recruit()

    def test_close_recruitment(self, recruiter):
        with pytest.raises(NotImplementedError):
            recruiter.close_recruitment()

    def test_reward_bonus(self, recruiter):
        with pytest.raises(NotImplementedError):
            recruiter.reward_bonus(None, 0.01, "You're great!")

    def test_verify_status_of(self, recruiter):
        with pytest.raises(NotImplementedError):
            recruiter.verify_status_of([])

    def test_external_submission_url(self, recruiter):
        assert recruiter.external_submission_url is None

    def test_rejects_questionnaire_from_returns_none(self, recruiter):
        dummy = mock.NonCallableMock()
        assert recruiter.rejects_questionnaire_from(participant=dummy) is None

    def test_notify_duration_exceeded_logs_only(self, recruiter):
        recruiter.notify_duration_exceeded(participants=[], reference_time=None)

    def test_backward_compat(self, recruiter):
        assert recruiter() is recruiter

    def test_normalize_entry_information(self, recruiter):
        normalized = recruiter.normalize_entry_information(
            {"assignmentId": "A", "workerId": "W", "hitId": "H", "extra_info": "E"}
        )
        assert normalized == {
            "assignment_id": "A",
            "worker_id": "W",
            "hit_id": "H",
            "entry_information": {"extra_info": "E"},
        }
        normalized = recruiter.normalize_entry_information(
            {"assignment_id": "A", "worker_id": "W", "hit_id": "H"}
        )
        assert normalized == {
            "assignment_id": "A",
            "worker_id": "W",
            "hit_id": "H",
        }


@pytest.mark.usefixtures("active_config")
class TestCLIRecruiter:
    @pytest.fixture
    def recruiter(self):
        from dallinger.recruiters import CLIRecruiter

        yield CLIRecruiter()

    def test_recruit_recruits_one_by_default(self, recruiter):
        result = recruiter.recruit()
        assert len(result) == 1

    def test_recruit_results_are_urls(self, recruiter):
        assert "/ad?recruiter=cli&assignmentId=" in recruiter.recruit()[0]

    def test_recruit_multiple(self, recruiter):
        assert len(recruiter.recruit(n=3)) == 3

    def test_open_recruitment_recruits_one_by_default(self, recruiter):
        result = recruiter.open_recruitment()
        assert len(result["items"]) == 1

    def test_open_recruitment_describes_how_it_works(self, recruiter):
        result = recruiter.open_recruitment()
        assert result["message"].startswith("Single recruitment link: http")
        assert 'Search for "New participant requested:"' in result["message"]

    def test_open_recruitment_multiple(self, recruiter):
        result = recruiter.open_recruitment(n=3)
        assert len(result["items"]) == 3

    def test_open_recruitment_results_are_urls(self, recruiter):
        result = recruiter.open_recruitment()
        assert "/ad?recruiter=cli&assignmentId=" in result["items"][0]

    def test_open_recruitment_with_zero(self, recruiter):
        result = recruiter.open_recruitment(n=0)
        assert result["items"] == []

    def test_close_recruitment(self, recruiter, caplog):
        with caplog.at_level(logging.INFO, logger="dallinger.recruiters"):
            recruiter.close_recruitment()
        assert caplog.messages == ["Recruitment closed."]

    def test_approve_hit(self, recruiter):
        assert recruiter.approve_hit("any assignment id")

    def test_reward_bonus(self, a, recruiter):
        p = a.participant()

        recruiter.reward_bonus(p, 0.01, "You're great!")

    def test_open_recruitment_uses_configured_mode(self, recruiter, active_config):
        active_config.extend({"mode": "new_mode"})
        result = recruiter.open_recruitment()
        assert "mode=new_mode" in result["items"][0]

    def test_on_task_completion__returns_event_type_and_new_status(self, recruiter):
        assert recruiter.on_task_completion() == {
            "new_status": "submitted",
            "action": "RecruiterSubmissionComplete",
        }

    def test_verify_status_of_is_harmless_noop(self, a, recruiter):
        p = a.participant()
        p.recruiter_id = "cli"
        recruiter.verify_status_of([p])


@pytest.mark.usefixtures("active_config")
class TestHotAirRecruiter:
    @pytest.fixture
    def recruiter(self):
        from dallinger.recruiters import HotAirRecruiter

        yield HotAirRecruiter()

    def test_recruit_recruits_one_by_default(self, recruiter):
        result = recruiter.recruit()
        assert len(result) == 1

    def test_recruit_results_are_urls(self, recruiter):
        assert "/ad?recruiter=hotair&assignmentId=" in recruiter.recruit()[0]

    def test_recruit_multiple(self, recruiter):
        assert len(recruiter.recruit(n=3)) == 3

    def test_open_recruitment_recruits_one_by_default(self, recruiter):
        result = recruiter.open_recruitment()
        assert len(result["items"]) == 1

    def test_open_recruitment_gives_the_recruitment_link(self, recruiter):
        message = recruiter.open_recruitment()["message"]
        assert message.startswith("Single recruitment link: http")
        assert message.endswith("/ad?recruiter=hotair&generate_tokens=1&mode=debug")

    def test_open_recruitment_multiple(self, recruiter):
        result = recruiter.open_recruitment(n=3)
        assert len(result["items"]) == 3

    def test_open_recruitment_results_are_urls(self, recruiter):
        result = recruiter.open_recruitment()
        assert "/ad?recruiter=hotair&assignmentId=" in result["items"][0]

    def test_close_recruitment(self, recruiter):
        recruiter.close_recruitment()

    def test_approve_hit(self, recruiter):
        assert recruiter.approve_hit("any assignment id")

    def test_reward_bonus(self, a, recruiter):
        recruiter.reward_bonus(a.participant(), 0.01, "You're great!")

    def test_open_recruitment_ignores_configured_mode(self, recruiter, active_config):
        active_config.extend({"mode": "new_mode"})
        result = recruiter.open_recruitment()
        assert "mode=debug" in result["items"][0]

    def test_on_task_completion__returns_event_type_and_new_status(self, recruiter):
        assert recruiter.on_task_completion() == {
            "new_status": "submitted",
            "action": "RecruiterSubmissionComplete",
        }

    def test_verify_status_of_is_harmless_noop(self, a, recruiter):
        p = a.participant()
        p.recruiter_id = "hotair"
        recruiter.verify_status_of([p])


class TestSimulatedRecruiter:
    @pytest.fixture
    def recruiter(self):
        from dallinger.recruiters import SimulatedRecruiter

        return SimulatedRecruiter()

    def test_recruit_returns_empty_result(self, recruiter):
        assert recruiter.recruit() == []

    def test_recruit_multiple_returns_empty_result(self, recruiter):
        assert recruiter.recruit(n=3) == []

    def test_open_recruitment_returns_empty_result(self, recruiter):
        assert recruiter.open_recruitment()["items"] == []

    def test_open_recruitment_multiple_returns_empty_result(self, recruiter):
        assert recruiter.open_recruitment(n=3)["items"] == []

    def test_on_task_completion__returns_event_type_and_new_status(self, recruiter):
        assert recruiter.on_task_completion() == {
            "new_status": "submitted",
            "action": "RecruiterSubmissionComplete",
        }

    def test_close_recruitment(self, recruiter):
        assert recruiter.close_recruitment() is None

    def test_verify_status_of_is_harmless_noop(self, a, recruiter):
        p = a.participant()
        p.recruiter_id = "sim"
        recruiter.verify_status_of([p])


class TestBotRecruiter:
    @pytest.fixture
    def recruiter(self):
        from dallinger.recruiters import BotRecruiter

        with mock.patch.multiple(
            "dallinger.recruiters", get_queue=mock.DEFAULT, get_base_url=mock.DEFAULT
        ) as mocks:
            mocks["get_base_url"].return_value = "fake_base_url"
            r = BotRecruiter()
            r._get_bot_factory = mock.Mock()
            yield r

    def test_recruit_returns_list(self, recruiter):
        result = recruiter.recruit(n=2)
        assert len(result) == 2

    def test_recruit_returns_urls(self, recruiter):
        result = recruiter.recruit()
        assert result[0].startswith("fake_base_url")

    def test_open_recruitment_returns_list(self, recruiter):
        result = recruiter.open_recruitment(n=2)
        assert len(result["items"]) == 2

    def test_open_recruitment_returns_urls(self, recruiter):
        result = recruiter.open_recruitment()
        assert result["items"][0].startswith("fake_base_url")

    def test_open_recruitment_describes_how_it_works(self, recruiter):
        result = recruiter.open_recruitment()
        assert "recruitment started using Mock" in result["message"]

    def test_close_recruitment(self, recruiter):
        recruiter.close_recruitment()

    def test_approve_hit(self, recruiter):
        assert recruiter.approve_hit("any assignment id")

    def test_reward_bonus(self, a, recruiter):
        recruiter.reward_bonus(a.participant(), 0.01, "You're great!")

    def test_on_task_completion__returns_event_type_and_new_status(self, recruiter):
        assert recruiter.on_task_completion() == {
            "new_status": "submitted",
            "action": "BotRecruiterSubmissionComplete",
        }

    def test_notify_duration_exceeded_rejects_participants(self, a, recruiter):
        bot = a.participant(recruiter_id="bots")

        recruiter.notify_duration_exceeded([bot], datetime.now())

        assert bot.status == "rejected"

    def test_verify_status_of_is_harmless_noop(self, a, recruiter):
        p = a.participant()
        p.recruiter_id = "bots"
        recruiter.verify_status_of([p])


@pytest.fixture
def notifies_admin():
    from dallinger.notifications import NotifiesAdmin

    mock_notifies_admin = mock.create_autospec(NotifiesAdmin)
    yield mock_notifies_admin


@pytest.fixture
def mailer():
    from dallinger.notifications import SMTPMailer

    mock_mailer = mock.create_autospec(SMTPMailer)
    yield mock_mailer


@pytest.fixture
def prolific_config(active_config):
    prolific_extensions = {
        "prolific_api_token": "fake Prolific API token",
        "prolific_api_version": "v1",
        "prolific_estimated_completion_minutes": 5,
        "prolific_is_custom_screening": True,
        "prolific_project": "My project",
        "prolific_recruitment_config": json.dumps(
            {"peripheral_requirements": ["audio", "microphone"]}
        ),
        "prolific_workspace": "My workspace",
        "publish_experiment": True,
    }
    active_config.extend(prolific_extensions)

    return active_config


@pytest.fixture
def prolificservice(prolific_config, fake_parsed_prolific_study):
    from dallinger.prolific import ProlificService

    service = mock.create_autospec(
        ProlificService,
        api_token=prolific_config.get("prolific_api_token"),
        api_version=prolific_config.get("prolific_api_version"),
    )

    service.create_study.return_value = fake_parsed_prolific_study
    service.add_participants_to_study.return_value = fake_parsed_prolific_study

    return service


@pytest.mark.usefixtures("prolific_config")
class TestProlificRecruiter:
    @pytest.fixture
    def recruiter(
        self,
        request,
        mailer,
        notifies_admin,
        prolificservice,
        hit_id_store,
        active_config,
    ):
        active_config.extend({"debug_recruiter": ""})
        from dallinger.recruiters import ProlificRecruiter

        with mock.patch.multiple(
            "dallinger.recruiters", os=mock.DEFAULT, get_base_url=mock.DEFAULT
        ) as mocks:
            mocks["get_base_url"].return_value = "http://fake-domain"
            mocks["os"].getenv.return_value = "fake-host-domain"
            r = ProlificRecruiter(store=hit_id_store)
            r.notifies_admin = notifies_admin
            r.mailer = mailer

            # We don't want to mock prolificservice in some tests
            if not hasattr(request, "param"):
                r.prolificservice = prolificservice

            return r

    def test_init_does_not_reload_loaded_config(self, recruiter, active_config):
        active_config.load.assert_not_called()

    def test_open_recruitment_with_valid_request(self, recruiter):
        result = recruiter.open_recruitment(n=5)

        kwargs = recruiter.prolificservice.create_study.call_args_list[0].kwargs
        assert kwargs.get("publish_experiment") is True
        assert result["message"] == "Study created on Prolific"

    def test_dev_recruiter_open_recruitment_says_study_is_simulated(
        self, hit_id_store, active_config, caplog
    ):
        from dallinger.recruiters import DevProlificRecruiter

        with mock.patch(
            "dallinger.recruiters.get_base_url", return_value="http://fake-domain"
        ):
            recruiter = DevProlificRecruiter(store=hit_id_store)

        with caplog.at_level("INFO", logger="dallinger.prolific"):
            result = recruiter.open_recruitment(n=5)

        expected = (
            "Prolific study simulated in debug mode; nothing was created on Prolific"
        )
        assert result["message"] == expected
        assert f"{expected}." in caplog.messages
        assert "Created unpublished draft study" not in caplog.text

    def test_open_recruitment_with_publication_suppressed(self, recruiter):
        recruiter.config["publish_experiment"] = False
        recruiter.open_recruitment(n=5)

        kwargs = recruiter.prolificservice.create_study.call_args_list[0].kwargs
        assert kwargs.get("publish_experiment") is False

    def test_open_recruitment_sets_up_completion_codes(self, recruiter, active_config):
        # Arrange
        recruiter.config["prolific_completion_config"] = json.dumps(
            {
                "FAILED_ATTENTION_CHECK": {
                    "actions": [
                        {
                            "action": "REMOVE_FROM_PARTICIPANT_GROUP",
                            "participant_group": "some group ID",
                        },
                        {
                            "action": "MANUALLY_REVIEW",
                        },
                    ],
                },
                "COMPLETED": {
                    "actions": [{"action": "AUTOMATICALLY_APPROVE"}],
                },
                "FIXED_SCREENOUT": {
                    "actions": [
                        {
                            "action": "FIXED_SCREEN_OUT_PAYMENT",
                            "fixed_screen_out_reward": 20,
                            "slots": 1,
                        }
                    ],
                },
            }
        )

        # Act
        recruiter.open_recruitment(n=1)

        # Assert
        kwargs = recruiter.prolificservice.create_study.call_args_list[0].kwargs
        codes_and_config = kwargs.get("completion_codes")
        assert {item["code_type"] for item in codes_and_config} == {
            "DEFAULT",
            "FAILED_ATTENTION_CHECK",
            "FIXED_SCREENOUT",
            "COMPLETED",
        }

        for record in codes_and_config:
            assert "code" in record  # We've added these

        code_map = json.loads(active_config.get("prolific_completion_codes"))
        assert {
            "DEFAULT",
            "FAILED_ATTENTION_CHECK",
            "FIXED_SCREENOUT",
            "COMPLETED",
        } == set(code_map.keys())

    def test_open_recruitment_raises_if_study_already_in_progress(self, recruiter):
        from dallinger.recruiters import ProlificRecruiterException

        recruiter.open_recruitment()
        with pytest.raises(ProlificRecruiterException):
            recruiter.open_recruitment()

    def test_open_recruitment_raises_if_running_on_localhost(self, recruiter):
        from dallinger.recruiters import ProlificRecruiterException

        recruiter.study_domain = None
        with pytest.raises(ProlificRecruiterException) as ex_info:
            recruiter.open_recruitment(n=1)

        assert ex_info.match("Can't run a Prolific Study from localhost")

    def test_get_status_without_current_study_does_not_call_prolific(self, recruiter):
        status = recruiter.get_status()

        recruiter.prolificservice.get_submissions.assert_not_called()
        recruiter.prolificservice.get_study.assert_not_called()
        recruiter.prolificservice.get_total_cost.assert_not_called()
        assert status.study_id == ""
        assert status.study_status == ""
        assert status.study_cost == 0
        assert status.participant_status_counts == {}

    def test_normalize_entry_information_standardizes_participant_data(self, recruiter):
        prolific_format = {
            "STUDY_ID": "some study ID",
            "PROLIFIC_PID": "some worker ID",
            "SESSION_ID": "some session ID",
        }

        dallinger_format = recruiter.normalize_entry_information(prolific_format)

        assert dallinger_format == {
            "hit_id": "some study ID",
            "worker_id": "some worker ID",
            "assignment_id": "some session ID",
            "entry_information": prolific_format,
        }

    @pytest.mark.usefixtures("experiment_dir_merged")
    @pytest.mark.parametrize(
        "worker_params, unique_id",
        [({"PROLIFIC_PID": "W1"}, "W1:A1"), ({}, None), ({"PROLIFIC_PID": "W2"}, None)],
    )
    def test_load_participant_returns_unique_id_for_the_prolific_pid(
        self, a, webapp, recruiter, worker_params, unique_id
    ):
        a.participant(recruiter_id="prolific", worker_id="W1", assignment_id="A1")

        with mock.patch(
            "dallinger.experiment.Experiment.recruiter",
            new_callable=mock.PropertyMock,
            return_value=recruiter,
        ):
            response = webapp.post(
                "/load-participant",
                data={"STUDY_ID": "S1", "SESSION_ID": "A1", **worker_params},
            )

        assert response.json["participant"].get("unique_id") == unique_id
        assert recruiter.on_task_completion() == {
            "new_status": "recruiter_submission_started",
        }

    @pytest.mark.usefixtures("experiment_dir_merged")
    def test_exit_page_includes_submission_prolific_button(self, a, webapp, recruiter):
        p = a.participant(recruiter_id="prolific")
        expected_url = recruiter.external_submission_url("DEFAULT")

        response = webapp.get(f"/recruiter-exit?participant_id={p.id}")

        assert expected_url in response.data.decode("utf-8")
        assert "unique_id: dallinger.identity.uniqueId" in response.data.decode("utf-8")

    def test_reward_bonus_passes_only_whats_needed(self, a, recruiter):
        participant = a.participant(assignment_id="some assignement")
        recruiter.reward_bonus(
            participant=participant,
            amount=2.99,
            reason="well done!",
        )

        recruiter.prolificservice.pay_session_bonus.assert_called_once_with(
            study_id=recruiter.current_study_id,
            worker_id=participant.worker_id,
            amount=2.99,
        )

    def test_reward_bonus_logs_exception(self, a, recruiter):
        from dallinger.prolific import ProlificServiceException

        recruiter.prolificservice.pay_session_bonus.side_effect = (
            ProlificServiceException("Boom!")
        )
        with mock.patch("dallinger.recruiters.logger") as mock_logger:
            recruiter.reward_bonus(
                participant=a.participant(),
                amount=2.99,
                reason="well done!",
            )

        mock_logger.exception.assert_called_once_with("Boom!")

    def test_approve_hit(self, recruiter):
        fake_id = "fake assignment id"
        recruiter.approve_hit(fake_id)

        recruiter.prolificservice.approve_participant_submission.assert_called_once_with(
            submission_id=fake_id
        )

    def test_approve_hit_logs_exception(self, recruiter):
        from dallinger.prolific import ProlificServiceException

        recruiter.prolificservice.approve_participant_submission.side_effect = (
            ProlificServiceException("Boom!")
        )
        with mock.patch("dallinger.recruiters.logger") as mock_logger:
            recruiter.approve_hit("fake-hit-id")

        mock_logger.exception.assert_called_once_with("Boom!")

    def test_recruit_calls_add_participants_to_study(self, recruiter):
        recruiter.open_recruitment()
        recruiter.recruit(n=1)

        recruiter.prolificservice.add_participants_to_study.assert_called_once_with(
            study_id="abcdefghijklmnopqrstuvwx", number_to_add=1
        )

    @pytest.mark.usefixtures("experiment_dir")
    def test_submission_listener_updates_status_and_enqueues_notification(
        self, a, queue, webapp, db_session
    ):
        participant = a.participant(assignment_id="some assignment ID")
        participant_id = participant.id
        exit_form_submission = {
            "assignmentId": participant.assignment_id,
            "participantId": f"{participant_id}",
            "somethingElse": "blah... whatever",
        }

        response = webapp.post(
            "/prolific-submission-listener", data=exit_form_submission
        )

        participant = db_session.merge(participant)
        assert response.status_code == 200
        assert participant.status == "submitted"
        queue.enqueue.assert_called_once_with(
            mock.ANY,
            "RecruiterSubmissionComplete",
            "some assignment ID",
            f"{participant_id}",
        )

    @pytest.mark.parametrize(
        "form",
        [
            {"assignmentId": "other"},
            {},
            {"assignmentId": "some assignment ID", "participantId": "999999"},
            {"assignmentId": "some assignment ID", "participantId": "abc"},
            {"assignmentId": "some assignment ID", "participantId": ""},
        ],
    )
    def test_submission_listener_refuses_unknown_participant_or_assignment(
        self, a, queue, webapp, db_session, form
    ):
        participant = a.participant(assignment_id="some assignment ID")
        response = webapp.post(
            "/prolific-submission-listener",
            data={"participantId": participant.id, **form},
        )

        assert response.status_code == 403
        assert db_session.merge(participant).status == "working"
        queue.enqueue.assert_not_called()

    def test_submission_listener_returns_the_experiments_refusal(
        self, a, queue, webapp, db_session
    ):
        participant = a.participant(assignment_id="some assignment ID")
        with mock.patch(
            "dallinger.experiment_server.experiment_server.Experiment"
        ) as Experiment:
            Experiment.return_value.check_worker_status.return_value = ("No", 403)
            response = webapp.post(
                "/prolific-submission-listener",
                data={
                    "assignmentId": "some assignment ID",
                    "participantId": participant.id,
                },
            )

        assert response.status_code == 403
        assert db_session.merge(participant).status == "working"
        queue.enqueue.assert_not_called()

    @pytest.mark.usefixtures("experiment_dir")
    def test_submission_listener_prevents_double_processing(self, a, queue, webapp):
        participant = a.participant(assignment_id="some assignment ID")
        participant_id = participant.id
        exit_form_submission = {
            "assignmentId": "some assignment ID",
            "participantId": f"{participant_id}",
            "somethingElse": "blah... whatever",
        }

        # Call twice
        webapp.post("/prolific-submission-listener", data=exit_form_submission)
        webapp.post("/prolific-submission-listener", data=exit_form_submission)

        # Just one job added to queue
        queue.enqueue.assert_called_once_with(
            mock.ANY,
            "RecruiterSubmissionComplete",
            "some assignment ID",
            f"{participant_id}",
        )

    def test_clean_qualification_attributes(self, recruiter):
        json_path = os.path.join(
            os.path.dirname(__file__), "datasets", "example_prolific_details.json"
        )
        with open(json_path, "r") as f:
            details = json.load(f)
        cleaned_details = recruiter.clean_qualification_attributes(details)
        assert details.keys() == cleaned_details.keys(), "Keys should be the same"
        requirements = cleaned_details["filters"]

        assert requirements == [
            {
                "type": "select",
                "attributes": [
                    {"label": "Spain", "name": "Spain", "value": True, "index": 5}
                ],
                "query": {
                    "id": "54bef0fafdf99b15608c504e",
                    "title": "Current Country of Residence",
                },
                "_cls": "web.eligibility.models.SelectAnswerEligibilityRequirement",
            },
            {
                "type": "select",
                "attributes": [
                    {"label": "Spain", "name": "Spain", "value": True, "index": 5}
                ],
                "query": {"id": "54ac6ea9fdf99b2204feb896", "title": "Nationality"},
                "_cls": "web.eligibility.models.SelectAnswerEligibilityRequirement",
            },
            {
                "type": "select",
                "attributes": [
                    {"label": "Spain", "name": "Spain", "value": True, "index": 5}
                ],
                "query": {
                    "id": "54ac6ea9fdf99b2204feb895",
                    "title": "Country of Birth",
                },
                "_cls": "web.eligibility.models.SelectAnswerEligibilityRequirement",
            },
            {
                "type": "select",
                "attributes": [
                    {"label": "Spanish", "name": "Spanish", "value": True, "index": 59}
                ],
                "query": {"id": "54ac6ea9fdf99b2204feb899", "title": "First Language"},
                "_cls": "web.eligibility.models.SelectAnswerEligibilityRequirement",
            },
            {
                "type": "select",
                "attributes": [
                    {
                        "label": "I was raised with my native language only",
                        "name": "I was raised with my native language only",
                        "value": True,
                        "index": 0,
                    }
                ],
                "query": {
                    "id": "59c2434b5364260001dc4b0a",
                    "title": "Were you raised monolingual?",
                },
                "_cls": "web.eligibility.models.SelectAnswerEligibilityRequirement",
            },
        ]

    def test_verify_status_triggers_corrections(self, a, recruiter, queue):
        p1 = a.participant(assignment_id="aaa111", recruiter_id="prolific")
        p2 = a.participant(assignment_id="bbb222", recruiter_id="prolific")

        # Set up mock response from Prolific regarding these participants:
        recruiter.prolificservice.get_assignments_for_study.return_value = {
            p1.assignment_id: {
                "participant_id": p1.assignment_id,
                "hit_id": "some-study-id",
                "worker_id": "some-prolific-worker-id-1",
                "started_at": "2021-05-20T11:23:00.457Z",
                "status": "RETURNED",
            },
            p2.assignment_id: {
                "participant_id": p2.assignment_id,
                "hit_id": "some-study-id",
                "worker_id": "some-prolific-worker-id-2",
                "started_at": "2021-05-20T11:24:00.457Z",
                "status": "TIMED-OUT",
            },
        }

        recruiter.verify_status_of([p1, p2])

        queue.enqueue.assert_has_calls(
            [
                mock.call(mock.ANY, "AssignmentReturned", "aaa111", p1.id),
                mock.call(mock.ANY, "AssignmentAbandoned", "bbb222", p2.id),
            ]
        )

    def test_verify_status_copes_with_assignments_not_in_prolific(
        self, a, recruiter, queue
    ):
        p1 = a.participant(assignment_id="aaa111", recruiter_id="prolific")
        p2 = a.participant(assignment_id="bbb222", recruiter_id="prolific")

        # Set up mock response from Prolific where only the first participant is included:
        recruiter.prolificservice.get_assignments_for_study.return_value = {
            p1.assignment_id: {
                "participant_id": p1.assignment_id,
                "hit_id": "some-study-id",
                "worker_id": "some-prolific-worker-id-1",
                "started_at": "2021-05-20T11:23:00.457Z",
                "status": "RETURNED",
            },
        }

        recruiter.verify_status_of([p1, p2])

        queue.enqueue.assert_has_calls(
            [
                mock.call(mock.ANY, "AssignmentReturned", "aaa111", p1.id),
            ]
        )

    def test_notify_duration_exceeded_triggers_worker_events(self, a, recruiter, queue):
        p1 = a.participant(assignment_id="aaa111", recruiter_id="prolific")

        # Set up mock response from Prolific where only the first participant is included:
        recruiter.prolificservice.get_participant_submission.return_value = {
            "participant_id": p1.assignment_id,
            "hit_id": "some-study-id",
            "worker_id": "some-prolific-worker-id-1",
            "started_at": "2021-05-20T11:23:00.457Z",
            "status": "RETURNED",
        }
        reference_time = datetime.now()

        recruiter.notify_duration_exceeded([p1], reference_time)

        queue.enqueue.assert_has_calls(
            [
                mock.call(mock.ANY, "AssignmentReturned", "aaa111", p1.id),
            ]
        )

    def test_validate_config_assert_publishing(self, a, recruiter):
        recruiter.config["publish_experiment"] = True
        recruiter.validate_config()

    def test_validate_config_assert_not_publishing(self, a, recruiter):
        recruiter.config["publish_experiment"] = False
        recruiter.validate_config()

    def test_screen_out_calls_service_with_correct_args(self, a, recruiter):
        participant = a.participant()
        participant.assignment_id = "test_submission_id"
        participant.base_payment = 2.00
        participant.bonus = 1.50

        mock_response = {
            "status": 204,
            "message": "The request to bulk screen out has been made successfully.",
            "payment_per_participant": {"amount": 3.50, "currency": "GBP"},
        }

        recruiter.prolificservice.get_study.return_value = {"is_custom_screening": True}
        recruiter.prolificservice.screen_out.return_value = mock_response

        recruiter._record_current_study_id("test_study_id")

        result = recruiter.screen_out(participant, bonus=3.50)

        recruiter.prolificservice.screen_out.assert_called_once_with(
            study_id="test_study_id",
            submission_ids=[participant.assignment_id],
            bonus_per_submission=3.50,
            increase_places=recruiter.config.get("auto_recruit", False),
        )

        assert participant.status == "screened_out"
        assert result == mock_response

    def test_screen_out_handles_rejection(self, a, recruiter):
        participant = a.participant()
        participant.assignment_id = "test_submission_id"
        participant.base_payment = 2.00
        participant.bonus = 1.50

        error_response = dict(
            {
                "status": 400,
                "message": "Screen out request denied",
                "error": "Payment too low",
            }
        )
        recruiter.prolificservice.get_study.return_value = {"is_custom_screening": True}
        recruiter.prolificservice.screen_out = mock.Mock(return_value=error_response)

        recruiter._record_current_study_id("test_study_id")

        with pytest.raises(ProlificScreenOutDenied) as exc_info:
            recruiter.screen_out(participant, bonus=3.50)

        expected_error = f"Prolific denied screen-out request for participant {participant.id}: {error_response['message']}"
        assert str(exc_info.value) == expected_error

        recruiter.prolificservice.screen_out.assert_called_once_with(
            study_id="test_study_id",
            submission_ids=[participant.assignment_id],
            bonus_per_submission=3.50,
            increase_places=recruiter.config.get("auto_recruit", False),
        )

        assert participant.status != "screened_out"


class TestRedisStore:
    @pytest.fixture
    def redis_store(self):
        from dallinger.recruiters import RedisStore

        rs = RedisStore()
        yield rs
        rs.clear()

    def test_that_its_a_store(self, redis_store):
        assert redis_store.get("some key") is None
        redis_store.set("some key", "some value")
        assert redis_store.get("some key") == "some value"


@pytest.fixture
def queue():
    from rq import Queue

    instance = mock.Mock(spec=Queue)
    with mock.patch("dallinger.recruiters.get_queue") as mock_q:
        mock_q.return_value = instance

        yield instance


@pytest.fixture
def hit_id_store():
    # We don't want to depend on redis in tests.
    # This class replicates the interface or our RedisStore for tests.
    class PrimitiveHITIDStore:
        def __init__(self):
            self._store = {}

        def set(self, key, value):
            self._store[key] = value

        def get(self, key):
            return self._store.get(key)

        def clear(self):
            self._store = {}

    return PrimitiveHITIDStore()


@pytest.mark.usefixtures("active_config", "db_session")
class TestMultiRecruiter:
    @pytest.fixture
    def recruiter(self, active_config):
        from dallinger.recruiters import MultiRecruiter

        active_config.extend({"recruiters": "cli: 2, hotair: 1"})
        return MultiRecruiter()

    def test_parse_spec(self, recruiter):
        assert recruiter.spec == [("cli", 2), ("hotair", 1)]

    def test_pick_recruiter(self, recruiter):
        recruiters = list(recruiter.recruiters(3))
        assert len(recruiters) == 2

        subrecruiter, count = recruiters[0]
        assert subrecruiter.nickname == "cli"
        assert count == 2

        subrecruiter, count = recruiters[1]
        assert subrecruiter.nickname == "hotair"
        assert count == 1

    def test_open_recruitment(self, recruiter):
        result = recruiter.open_recruitment(n=3)
        assert len(result["items"]) == 3
        assert result["items"][0].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result["items"][1].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result["items"][2].startswith(
            "http://localhost:5000/ad?recruiter=hotair"
        )

    def test_open_recruitment_over_recruit(self, recruiter):
        result = recruiter.open_recruitment(n=5)
        assert len(result["items"]) == 3
        assert result["items"][0].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result["items"][1].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result["items"][2].startswith(
            "http://localhost:5000/ad?recruiter=hotair"
        )

    def test_open_recruitment_twice(self, recruiter):
        result = recruiter.open_recruitment(n=1)
        assert len(result["items"]) == 1
        assert result["items"][0].startswith("http://localhost:5000/ad?recruiter=cli")

        result2 = recruiter.open_recruitment(n=3)
        assert len(result2["items"]) == 2
        assert result2["items"][0].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result2["items"][1].startswith(
            "http://localhost:5000/ad?recruiter=hotair"
        )

    def test_recruit(self, recruiter):
        result = recruiter.recruit(n=3)
        assert len(result) == 3
        assert result[0].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[1].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[2].startswith("http://localhost:5000/ad?recruiter=hotair")

    def test_over_recruit(self, recruiter):
        result = recruiter.recruit(n=5)
        assert len(result) == 3
        assert result[0].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[1].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[2].startswith("http://localhost:5000/ad?recruiter=hotair")

    def test_recruit_partial(self, recruiter):
        result = recruiter.open_recruitment(n=1)
        assert len(result["items"]) == 1
        assert result["items"][0].startswith("http://localhost:5000/ad?recruiter=cli")

        result2 = recruiter.recruit(n=3)
        assert len(result2) == 2
        assert result2[0].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result2[1].startswith("http://localhost:5000/ad?recruiter=hotair")

        result3 = recruiter.recruit(n=2)
        assert len(result3) == 0

    def test_recruit_batches(self, active_config):
        from dallinger.recruiters import MultiRecruiter

        active_config.extend({"recruiters": "cli: 2, hotair: 1, cli: 3, hotair: 2"})
        recruiter = MultiRecruiter()
        result = recruiter.recruit(n=10)
        assert len(result) == 8
        assert result[0].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[1].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[2].startswith("http://localhost:5000/ad?recruiter=hotair")
        assert result[3].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[4].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[5].startswith("http://localhost:5000/ad?recruiter=cli")
        assert result[6].startswith("http://localhost:5000/ad?recruiter=hotair")
        assert result[7].startswith("http://localhost:5000/ad?recruiter=hotair")

    def test_close_recruitment(self, recruiter):
        patch1 = mock.patch("dallinger.recruiters.CLIRecruiter.close_recruitment")
        patch2 = mock.patch("dallinger.recruiters.HotAirRecruiter.close_recruitment")
        with patch1 as f1, patch2 as f2:
            recruiter.close_recruitment()
            f1.assert_called_once()
            f2.assert_called_once()


class TestProlificHitsFiltering:
    def test_prolific_hits_filters_by_app_annotation(self, active_config, capsys):
        from dallinger.prolific import ProlificService
        from dallinger.recruiters import ProlificRecruiter

        active_config.extend(
            {"prolific_api_token": "tok", "prolific_api_version": "v1"}
        )
        service = ProlificService(
            api_token="tok",
            api_version="v1",
            referer_header="https://example.com",
        )
        page_1 = {
            "results": [
                {
                    "id": "study-1",
                    "name": "Study One",
                    "internal_name": "app-1",
                    "status": "ACTIVE",
                    "date_created": "2026-01-01T00:00:00Z",
                },
            ],
            "_links": {"next": {"href": "https://api.prolific.com/studies/?page=2"}},
        }
        page_2 = {
            "results": [
                {
                    "id": "study-2",
                    "name": "Study Two",
                    "internal_name": "app-2",
                    "status": "ACTIVE",
                    "date_created": "2026-01-02T00:00:00Z",
                },
            ],
            "_links": {"next": {"href": None}},
        }
        recruiter = ProlificRecruiter()
        with (
            mock.patch.object(service, "_req", side_effect=[page_1, page_2]),
            mock.patch.object(recruiter, "load_service", return_value=service),
        ):
            recruiter.hits(app="app-2", sandbox=False)

        out = capsys.readouterr().out
        assert "study-2" in out
        assert "study-1" not in out


class TestRemovedRecruiterReconciliation:
    def test_run_status_check_skips_historical_mturk_participants(self):
        from dallinger.recruiters import run_status_check

        old_p = mock.Mock(recruiter_id="mturk")
        active_p = mock.Mock(recruiter_id="hotair")
        active_recruiter = mock.Mock()

        with (
            mock.patch("dallinger.recruiters.session") as mock_session,
            mock.patch(
                "dallinger.recruiters.by_name", return_value=active_recruiter
            ) as mock_by_name,
        ):
            mock_session.query.return_value.all.return_value = [old_p, active_p]
            run_status_check()

        mock_by_name.assert_called_once_with("hotair")
        active_recruiter.verify_status_of.assert_called_once_with([active_p])

    def test_clock_run_check_skips_historical_mturk_participants(self, active_config):
        from datetime import datetime, timedelta

        from dallinger.heroku.clock import run_check

        reference_time = datetime.now()
        old_p = mock.Mock(
            id=1,
            status="working",
            recruiter_id="mturk",
            creation_time=reference_time - timedelta(hours=10),
        )
        active_p = mock.Mock(
            id=2,
            status="working",
            recruiter_id="hotair",
            creation_time=reference_time - timedelta(hours=10),
        )
        active_recruiter = mock.Mock()
        active_config.extend({"duration": 0.1})

        with mock.patch(
            "dallinger.heroku.clock.recruiters.by_name", return_value=active_recruiter
        ) as mock_by_name:
            run_check([old_p, active_p], active_config, reference_time)

        mock_by_name.assert_called_once_with("hotair")
        active_recruiter.notify_duration_exceeded.assert_called_once_with(
            [active_p], reference_time
        )
