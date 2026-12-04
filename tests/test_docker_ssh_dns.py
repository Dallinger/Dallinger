import importlib
from socket import gaierror
from unittest import mock

import click
import pytest
from click.testing import CliRunner

docker_ssh_module = importlib.import_module("dallinger.command_line.docker_ssh")


def _ipv4_lookup(mapping):
    def fake_gethostbyname_ex(hostname):
        if any(len(label) > 63 for label in hostname.split(".")):
            raise UnicodeError("label empty or too long")
        if hostname in mapping:
            addresses = mapping[hostname]
            if isinstance(addresses, str):
                addresses = [addresses]
            return hostname, [], addresses
        raise gaierror("[Errno -2] Name or service not known")

    return fake_gethostbyname_ex


def test_dns_check_passes_when_hostname_matches_server():
    with mock.patch.object(
        docker_ssh_module,
        "gethostbyname_ex",
        _ipv4_lookup({"ssh.example.com": "1.2.3.4", "app.dns.example.com": "1.2.3.4"}),
    ):
        docker_ssh_module._check_experiment_hostname_dns(
            "ssh.example.com", "app.dns.example.com"
        )


def test_dns_check_with_allow_private_ip_only_requires_hostname_to_resolve(capsys):
    with mock.patch.object(
        docker_ssh_module,
        "gethostbyname_ex",
        _ipv4_lookup({"lab-pc": "10.0.0.5", "app.lab.example.com": "203.0.113.7"}),
    ):
        docker_ssh_module._check_experiment_hostname_dns(
            "lab-pc", "app.lab.example.com", allow_private_ip=True
        )
        with pytest.raises(click.Abort):
            docker_ssh_module._check_experiment_hostname_dns(
                "lab-pc", "missing.lab.example.com", allow_private_ip=True
            )

    output = capsys.readouterr().out
    assert "not compared with the SSH host's address" in output
    assert "public IP that forwards ports 80 and 443" in output


def test_dns_check_reports_unresolved_hostname_instead_of_true(capsys):
    with mock.patch.object(
        docker_ssh_module,
        "gethostbyname_ex",
        _ipv4_lookup({"ssh.example.com": "13.40.159.13"}),
    ):
        with pytest.raises(click.Abort):
            docker_ssh_module._check_experiment_hostname_dns(
                "ssh.example.com", "snets_rand_v3.manu-cap.experiments.com"
            )

    output = capsys.readouterr().out
    assert "13.40.159.13" in output
    assert "True" not in output
    assert "nothing (the name did not resolve)" in output
    assert "--dns-host" in output
    assert "https://dnschecker.org/#A/snets_rand_v3.manu-cap.experiments.com" in output


def test_dns_check_reports_ip_mismatch_and_ttl_hint(capsys):
    with mock.patch.object(
        docker_ssh_module,
        "gethostbyname_ex",
        _ipv4_lookup(
            {"ssh.example.com": "13.40.159.13", "app.old.example.com": "9.9.9.9"}
        ),
    ):
        with pytest.raises(click.Abort):
            docker_ssh_module._check_experiment_hostname_dns(
                "ssh.example.com", "app.old.example.com"
            )

    output = capsys.readouterr().out
    assert "13.40.159.13" in output
    assert "9.9.9.9" in output
    assert "5-minute TTL" in output
    assert "https://dnschecker.org/#A/app.old.example.com" in output


def test_dns_check_reports_unresolved_server_name(capsys):
    with mock.patch.object(
        docker_ssh_module,
        "gethostbyname_ex",
        _ipv4_lookup({"app.dns.example.com": "1.2.3.4"}),
    ):
        with pytest.raises(click.Abort):
            docker_ssh_module._check_experiment_hostname_dns(
                "ssh.example.com", "app.dns.example.com"
            )

    output = capsys.readouterr().out
    assert "The server name (ssh.example.com) did not resolve" in output
    assert "The experiment hostname currently resolves to 1.2.3.4." in output
    assert "host configured for --server" in output
    assert "--dns-host is correct" not in output


def test_dns_check_suggests_aws_hostname_for_unresolved_ec2_server(capsys, monkeypatch):
    aws = "ec2-203-0-113-10.compute-1.amazonaws.com"
    hosts = {
        aws: {"host": aws, "ec2_instance_id": "i-1"},
        "lab.example": {"host": "lab.example", "ec2_instance_id": "i-1"},
    }
    monkeypatch.setattr(docker_ssh_module, "get_configured_hosts", lambda: hosts)
    with mock.patch.object(docker_ssh_module, "gethostbyname_ex", _ipv4_lookup({})):
        with pytest.raises(click.Abort):
            docker_ssh_module._check_experiment_hostname_dns(
                "lab.example", "lab.example"
            )

    output = capsys.readouterr().out
    assert "The server name (lab.example) did not resolve" in output
    assert f"try --server {aws}." in output
    assert "last 15 minutes" in output
    assert "up to about 5 minutes" not in output

    # An unresolved AWS hostname itself must not suggest the custom DNS name.
    with mock.patch.object(docker_ssh_module, "gethostbyname_ex", _ipv4_lookup({})):
        with pytest.raises(click.Abort):
            docker_ssh_module._check_experiment_hostname_dns(aws, "lab.example")

    aws_output = capsys.readouterr().out
    assert f"The server name ({aws}) did not resolve" in aws_output
    assert "try --server" not in aws_output
    assert "last 15 minutes" not in aws_output
    assert "host configured for --server" in aws_output


def test_dns_check_treats_malformed_hostname_as_unresolved(capsys):
    # The idna codec raises UnicodeError (not OSError) for oversized labels.
    with mock.patch.object(
        docker_ssh_module,
        "gethostbyname_ex",
        _ipv4_lookup({"ssh.example.com": "13.40.159.13"}),
    ):
        with pytest.raises(click.Abort):
            docker_ssh_module._check_experiment_hostname_dns(
                "ssh.example.com", f"{'a' * 70}.example.com"
            )

    assert "nothing (the name did not resolve)" in capsys.readouterr().out


@pytest.mark.parametrize(
    "server_info, dns_host, expected",
    [
        ({"host": "lab.example.org"}, None, "lab.example.org"),
        ({"host": "lab.example.org:2222"}, None, "lab.example.org"),
        ({"host": "1.2.3.4"}, None, None),
        ({"host": "1.2.3.4:2222"}, None, None),
        ({"host": "::1"}, None, None),
        ({"host": "[::1]:2222"}, None, None),
        ({"host": "[2001:db8::1]"}, None, None),
        ({"host": "1.2.3.4", "dns_host": "lab.example.org"}, None, "lab.example.org"),
        (
            {"host": "lab.example.org", "dns_host": "saved.example.org"},
            None,
            "saved.example.org",
        ),
        (
            {"host": "lab.example.org", "dns_host": "saved.example.org"},
            "explicit.example.org",
            "explicit.example.org",
        ),
    ],
)
def test_resolve_dns_host(server_info, dns_host, expected):
    assert docker_ssh_module.resolve_dns_host(server_info, dns_host) == expected


@pytest.mark.parametrize(
    "server_info, dns_host, expected",
    [
        ({"host": "1.2.3.4", "dns_host": "lab.example.org"}, None, "lab.example.org"),
        ({"host": "1.2.3.4", "dns_host": "lab.example.org"}, "other.org", "other.org"),
        ({"host": "lab.example.org:2222"}, None, "lab.example.org"),
    ],
)
def test_classic_hostname_uses_the_explicit_then_saved_dns_host(
    server_info, dns_host, expected
):
    hostname = docker_ssh_module._classic_hostname(server_info, "myapp", None, dns_host)
    assert hostname == f"myapp.{expected}"


@pytest.mark.parametrize("host", ["1.2.3.4:2222", "[2001:db8::1]:2222"])
def test_ip_server_without_a_dns_host_is_refused(capsys, host):
    with pytest.raises(click.Abort):
        docker_ssh_module._classic_hostname({"host": host}, "myapp", None, None)
    output = capsys.readouterr().out
    ipv6 = host.startswith("[")
    assert ("nip.io" in output) != ipv6
    assert ("classic ingress needs IPv4" in output) == ipv6


@pytest.mark.parametrize(
    "ip_addr, ingress, default_ingress, aborts",
    [
        ("172.22.51.95", None, None, True),
        ("100.101.102.103", None, None, True),
        (["10.0.0.1", "192.168.1.2"], None, None, True),
        ("172.22.51.95", "cloudflare", None, False),
        ("172.22.51.95", None, "cloudflare", False),
        ("13.40.159.13", None, None, False),
        (["10.0.0.1", "13.40.159.13"], None, None, False),
        ("127.0.0.1", None, None, False),
        ("0.0.0.0", None, None, False),
    ],
)
def test_classic_ingress_requires_a_public_server(
    monkeypatch, ip_addr, ingress, default_ingress, aborts
):
    host_record = {"host": "lab-pc:2222", "user": "ubuntu"}
    if default_ingress:
        host_record["default_ingress"] = default_ingress
    monkeypatch.setattr(docker_ssh_module, "CONFIGURED_HOSTS", {"lab-pc": host_record})
    monkeypatch.setattr(
        docker_ssh_module, "gethostbyname_ex", _ipv4_lookup({"lab-pc": ip_addr})
    )
    if aborts:
        with pytest.raises(click.ClickException) as excinfo:
            docker_ssh_module._check_classic_ingress_reachable("lab-pc", ingress)
        output = excinfo.value.message
        assert "--ingress cloudflare" in output
        assert "servers add --host lab-pc:2222 --default-ingress cloudflare`" in output
        assert "--allow-private-ip" in output
    else:
        docker_ssh_module._check_classic_ingress_reachable("lab-pc", ingress)


@pytest.mark.parametrize(
    "allow_private_ip, update, checked",
    [(False, False, True), (True, False, False), (False, True, False)],
)
def test_classic_ingress_check_is_skipped_by_allow_private_ip_and_update(
    monkeypatch, allow_private_ip, update, checked
):
    check = mock.Mock()
    monkeypatch.setattr(docker_ssh_module, "_check_classic_ingress_reachable", check)
    monkeypatch.setattr(docker_ssh_module, "CONFIGURED_HOSTS", {"lab-pc": {}})
    monkeypatch.setattr(docker_ssh_module, "get_experiment_files", lambda path: [])
    monkeypatch.setattr(
        docker_ssh_module, "get_config", mock.Mock(side_effect=LookupError)
    )

    with pytest.raises(LookupError):
        docker_ssh_module._deploy_in_mode(
            app_name=None,
            archive_path=None,
            config_options=(),
            dns_host=None,
            mode="live",
            server="lab-pc",
            update=update,
            local_build=False,
            push_build=False,
            allow_private_ip=allow_private_ip,
        )
    assert check.called == checked


def test_servers_add_warns_about_private_network(monkeypatch):
    monkeypatch.setattr(docker_ssh_module, "prepare_server", mock.Mock())
    monkeypatch.setattr(docker_ssh_module, "get_configured_hosts", lambda: {})
    monkeypatch.setattr(
        docker_ssh_module,
        "_config_contact_email",
        lambda *a: ("a@b.org", "~/.dallingerconfig"),
    )
    store_host = mock.Mock()
    monkeypatch.setattr(docker_ssh_module, "store_host", store_host)
    write_server_files = mock.Mock()
    monkeypatch.setattr(docker_ssh_module, "_write_server_files", write_server_files)
    monkeypatch.setattr(
        docker_ssh_module, "gethostbyname_ex", _ipv4_lookup({"lab-pc": "10.0.0.1"})
    )

    result = CliRunner().invoke(
        docker_ssh_module.servers, ["add", "--host", "lab-pc", "--user", "ubuntu"]
    )

    assert result.exit_code == 0, result.output
    store_host.assert_called_once()
    assert store_host.call_args.args[0]["contact_email"] == "a@b.org"
    assert write_server_files.call_args.kwargs == {"replace": False}
    assert "Warning: lab-pc has a private IP address (10.0.0.1)" in result.output
    assert "--host lab-pc --default-ingress cloudflare" in result.output


def test_servers_add_saves_only_a_valid_contact_email(monkeypatch):
    monkeypatch.setattr(docker_ssh_module, "prepare_server", mock.Mock())
    monkeypatch.setattr(docker_ssh_module, "get_configured_hosts", lambda: {})
    # The placeholder from global_config_defaults.txt.
    monkeypatch.setattr(
        docker_ssh_module,
        "_config_contact_email",
        lambda *a: ("???", "~/.dallingerconfig"),
    )
    store_host = mock.Mock()
    monkeypatch.setattr(docker_ssh_module, "store_host", store_host)
    monkeypatch.setattr(docker_ssh_module, "_write_server_files", mock.Mock())
    add = ["add", "--host", "lab.example.org"]

    result = CliRunner().invoke(docker_ssh_module.servers, add)
    assert result.exit_code == 0, result.output
    assert "contact_email" not in store_host.call_args.args[0]

    # A placeholder saved by an earlier version gives way to a fixed config.
    saved = {"host": "lab.example.org", "contact_email": "XXX@gmail.com"}
    monkeypatch.setattr(
        docker_ssh_module, "get_configured_hosts", lambda: {saved["host"]: saved}
    )
    monkeypatch.setattr(
        docker_ssh_module,
        "_config_contact_email",
        lambda *a: ("a@b.org", "~/.dallingerconfig"),
    )
    result = CliRunner().invoke(docker_ssh_module.servers, add)
    assert result.exit_code == 0, result.output
    assert store_host.call_args.args[0]["contact_email"] == "a@b.org"
    assert docker_ssh_module._server_tls(saved) == "tls a@b.org"

    store_host.reset_mock()
    for invalid in (
        "nobody",
        "XXX@gmail.com",
        "???@b.org",
        "Me <me@b.org>",
        '"a b"@b.org',
        "`a`@b.org",
        "<me@b.org>",
        "me@b.org}",
        "me@b.org;",
    ):
        result = CliRunner().invoke(
            docker_ssh_module.servers, add + ["--contact-email", invalid]
        )
        assert result.exit_code == 2
        assert "Invalid value for '--contact-email'" in result.output
    store_host.assert_not_called()

    result = CliRunner().invoke(
        docker_ssh_module.servers,
        add + ["--contact-email", "o'brien+lab@mail.example.org"],
    )
    assert result.exit_code == 0, result.output
    assert store_host.call_args.args[0]["contact_email"] == (
        "o'brien+lab@mail.example.org"
    )


def test_server_commands_ignore_an_experiments_contact_email(tmp_path, monkeypatch):
    home, experiment = tmp_path / "home", tmp_path / "experiment"
    home.mkdir()
    experiment.mkdir()
    user_config = home / ".dallingerconfig"
    user_config.write_text("[Parameters]\ncontact_email_on_error = me@example.org\n")
    (experiment / "config.txt").write_text(
        "[Parameters]\ncontact_email_on_error = exp@example.org\n"
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(experiment)
    monkeypatch.setattr("dallinger.config.config", None)
    monkeypatch.setattr(docker_ssh_module, "prepare_server", mock.Mock())
    monkeypatch.setattr(docker_ssh_module, "get_configured_hosts", lambda: {})
    store_host = mock.Mock()
    monkeypatch.setattr(docker_ssh_module, "store_host", store_host)
    monkeypatch.setattr(docker_ssh_module, "_write_server_files", mock.Mock())

    result = CliRunner().invoke(
        docker_ssh_module.servers, ["add", "--host", "lab.example.org"]
    )

    assert result.exit_code == 0, result.output
    assert store_host.call_args.args[0]["contact_email"] == "me@example.org"
    assert (
        "Let's Encrypt contact email: me@example.org (from ~/.dallingerconfig)."
        in result.output
    )

    # A deploy also reads config.txt, but its placeholder doesn't hide a real email.
    (experiment / "config.txt").write_text(
        "[Parameters]\ncontact_email_on_error = XXX@gmail.com\n"
    )
    monkeypatch.setattr("dallinger.config.config", None)
    server = {"host": "lab.example.org"}
    assert docker_ssh_module._server_tls(server, experiment=True) == (
        "tls me@example.org"
    )

    # Without one in ~/.dallingerconfig, only a deploy uses the experiment's.
    (experiment / "config.txt").write_text(
        "[Parameters]\ncontact_email_on_error = exp@example.org\n"
    )
    user_config.write_text("[Parameters]\ncontact_email_on_error = ???\n")
    monkeypatch.setattr("dallinger.config.config", None)
    with pytest.raises(click.ClickException) as error:
        docker_ssh_module._server_tls(server)
    assert "from ~/.dallingerconfig is '???', not an email address" in str(error.value)
    assert "servers add --host lab.example.org --contact-email <email>" in str(
        error.value
    )
    assert docker_ssh_module._server_tls(server, experiment=True) == (
        "tls exp@example.org"
    )

    # A loopback server uses internal TLS, so no email is announced.
    result = CliRunner().invoke(
        docker_ssh_module.servers,
        ["add", "--host", "127.0.0.1", "--contact-email", "me@example.org"],
    )
    assert result.exit_code == 0, result.output
    assert "Let's Encrypt" not in result.output


def test_servers_add_keeps_saved_fields_unless_given(monkeypatch):
    saved = {
        "host": "lab.example.org",
        "user": "ubuntu",
        "default_ingress": "cloudflare",
        "dns_host": "lab.example.org",
        "ec2_instance_id": "i-1",
    }
    monkeypatch.setattr(
        docker_ssh_module, "get_configured_hosts", lambda: {saved["host"]: saved}
    )
    prepare_server, store_host = mock.Mock(), mock.Mock()
    monkeypatch.setattr(docker_ssh_module, "prepare_server", prepare_server)
    monkeypatch.setattr(docker_ssh_module, "store_host", store_host)
    monkeypatch.setattr(docker_ssh_module, "_write_server_files", mock.Mock())
    add = ["add", "--host", "lab.example.org", "--contact-email", "me@example.org"]

    result = CliRunner().invoke(docker_ssh_module.servers, add)
    assert result.exit_code == 0, result.output
    prepare_server.assert_called_once_with("lab.example.org", "ubuntu")
    assert store_host.call_args.args[0] == {**saved, "contact_email": "me@example.org"}

    result = CliRunner().invoke(
        docker_ssh_module.servers,
        add + ["--user", "root", "--default-ingress", "classic"],
    )
    assert result.exit_code == 0, result.output
    stored = store_host.call_args.args[0]
    assert (stored["user"], stored["default_ingress"]) == ("root", "classic")
    # Suggested re-registration commands can therefore name only the changes.
    assert docker_ssh_module._servers_add_command(stored, dns_host="<name>") == (
        "dallinger docker-ssh servers add --host lab.example.org --dns-host '<name>'"
    )
