import json
import re
import subprocess
from io import BytesIO

import pytest

from docker_push_latest_if_changed import _get_image
from docker_push_latest_if_changed import _get_image_key
from docker_push_latest_if_changed import _has_image_changed
from docker_push_latest_if_changed import _push_image
from docker_push_latest_if_changed import _run_in_image
from docker_push_latest_if_changed import _tag_image
from docker_push_latest_if_changed import ImageKey
from docker_push_latest_if_changed import ImageNotFoundError
from docker_push_latest_if_changed import main
from testing.helpers import Image
from testing.helpers import are_two_images_on_registry_the_same
from testing.helpers import is_image_on_registry
from testing.helpers import is_local_image_the_same_on_registry


IMAGE_KEY_RE_SUFFIX = (
    r"ImageKey\(commands_hash='(?P<commands_hash>\w+)', "
    r"packages_hash='(?P<packages_hash>\w+)'"
)


def test_push_new_image(
    capsys,
    fake_docker_registry,
    fake_image_foo_name,
    fake_image_bar_name,
):
    source = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:foo')
    _tag_image(source.name, source.uri, is_dry_run=False)

    target = _get_image(f'{fake_docker_registry}/{fake_image_bar_name}:latest')
    _tag_image(target.name, target.uri, is_dry_run=False)

    assert not is_image_on_registry(source)
    assert not is_image_on_registry(target)
    _push_image(target.uri, is_dry_run=False)
    out, _ = capsys.readouterr()
    assert f'Pushing image {target.uri}' in out
    assert not is_image_on_registry(source)
    assert is_image_on_registry(target)

    main(('--source', source.uri, '--target', target.uri))

    assert are_two_images_on_registry_the_same(source, target)
    assert is_local_image_the_same_on_registry(source, target)


def test_push_new_image_dry_run(
    capsys,
    fake_docker_registry,
    fake_image_foo_name,
    fake_image_bar_name,
):
    source = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:foo')
    _tag_image(source.name, source.uri, is_dry_run=False)

    target = _get_image(f'{fake_docker_registry}/{fake_image_bar_name}:latest')
    _tag_image(target.name, target.uri, is_dry_run=False)

    assert not is_image_on_registry(source)
    assert not is_image_on_registry(target)
    _push_image(target.uri, is_dry_run=False)
    out, _ = capsys.readouterr()
    assert f'Pushing image {target.uri}' in out
    assert not is_image_on_registry(source)
    assert is_image_on_registry(target)

    main(('--source', source.uri, '--target', target.uri, '--dry-run'))
    out, _ = capsys.readouterr()
    assert 'Image was not actually tagged since this is a dry run' in out
    assert 'Image was not actually pushed since this is a dry run' in out
    assert not is_image_on_registry(source)
    assert is_image_on_registry(target)


def test_two_same_images(capsys, fake_docker_registry, fake_image_foo_name):
    source = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:foo')
    _tag_image(source.name, source.uri, is_dry_run=False)

    target = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:latest')
    _tag_image(target.name, target.uri, is_dry_run=False)

    assert not is_image_on_registry(source)
    assert not is_image_on_registry(target)
    _push_image(target.uri, is_dry_run=False)
    out, _ = capsys.readouterr()
    assert f'Pushing image {target.uri}' in out
    assert not is_image_on_registry(source)
    assert is_image_on_registry(target)

    main(('--source', source.uri, '--target', target.uri))
    out, _ = capsys.readouterr()
    assert f'Pushing image {target.uri}' not in out
    assert 'Image has NOT changed' in out
    assert are_two_images_on_registry_the_same(source, target)
    assert is_local_image_the_same_on_registry(source, target)


def test_two_same_images_with_different_packages(
    capsys,
    fake_docker_registry,
    fake_baz_dummy_deb_images,
):
    baz_dummy_deb_name, baz_no_dummy_deb_name = fake_baz_dummy_deb_images
    source = _get_image(f'{fake_docker_registry}/{baz_dummy_deb_name}:baz')
    _tag_image(source.name, source.uri, is_dry_run=False)

    target = _get_image(
        f'{fake_docker_registry}/{baz_no_dummy_deb_name}:latest'
    )
    _tag_image(target.name, target.uri, is_dry_run=False)

    assert not is_image_on_registry(source)
    assert not is_image_on_registry(target)
    _push_image(target.uri, is_dry_run=False)
    out, _ = capsys.readouterr()
    assert f'Pushing image {target.uri}' in out
    assert not is_image_on_registry(source)
    assert is_image_on_registry(target)

    main(('--source', source.uri, '--target', target.uri))

    out, _ = capsys.readouterr()
    source_key = ImageKey(
        **re.search(
            f'Source key: {IMAGE_KEY_RE_SUFFIX}',
            out,
        ).groupdict()
    )
    target_key = ImageKey(
        **re.search(
            f'Target key: {IMAGE_KEY_RE_SUFFIX}',
            out,
        ).groupdict()
    )
    assert source_key.packages_hash != target_key.packages_hash
    assert source_key.commands_hash == target_key.commands_hash

    assert are_two_images_on_registry_the_same(source, target)
    assert is_local_image_the_same_on_registry(source, target)


def test_no_target(fake_docker_registry, fake_image_foo_name):
    source = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:foo')
    _tag_image(fake_image_foo_name, source.uri, is_dry_run=False)

    expected_target = _get_image(
        f'{fake_docker_registry}/{fake_image_foo_name}:latest'
    )

    assert not is_image_on_registry(source)
    assert not is_image_on_registry(expected_target)
    main(('--source', source.uri))

    assert is_local_image_the_same_on_registry(source, expected_target)


def test_no_previous_image(fake_docker_registry, fake_image_foo_name):
    source = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:foo')
    _tag_image(fake_image_foo_name, source.uri, is_dry_run=False)

    target = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:latest')
    _tag_image(target.name, target.uri, is_dry_run=False)

    assert not is_image_on_registry(source)
    assert not is_image_on_registry(target)
    main(('--source', source.uri, '--target', target.uri))

    assert are_two_images_on_registry_the_same(source, target)
    assert is_local_image_the_same_on_registry(source, target)


def test_omit_target_tag(fake_docker_registry, fake_image_foo_name):
    source = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:foo')
    _tag_image(fake_image_foo_name, source.uri, is_dry_run=False)

    target = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}')
    _tag_image(target.name, target.uri, is_dry_run=False)

    assert not is_image_on_registry(source)
    assert not is_image_on_registry(target)
    main(('--source', source.uri, '--target', target.uri))

    expected_target = _get_image(
        f'{fake_docker_registry}/{fake_image_foo_name}:latest'
    )

    assert are_two_images_on_registry_the_same(source, expected_target)
    assert is_local_image_the_same_on_registry(source, expected_target)


def test_source_has_no_tag(fake_docker_registry, fake_image_foo_name):
    source = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}')
    _tag_image(fake_image_foo_name, source.uri, is_dry_run=False)

    target = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:latest')
    _tag_image(target.name, target.uri, is_dry_run=False)

    with pytest.raises(ValueError) as excinfo:
        main(('--source', source.uri, '--target', target.uri))
    assert f'{source.uri} does not have a tag!' in str(excinfo.value)


def test_source_and_target_have_the_same_tag(
    fake_docker_registry,
    fake_image_foo_name,
    fake_image_bar_name,
):
    source = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:latest')
    _tag_image(fake_image_foo_name, source.uri, is_dry_run=False)

    target = _get_image(f'{fake_docker_registry}/{fake_image_foo_name}:latest')
    _tag_image(target.name, target.uri, is_dry_run=False)

    with pytest.raises(ValueError) as excinfo:
        main(('--source', source.uri, '--target', target.uri))
    assert 'repo:tags cannot be the same' in str(excinfo.value)


def test_image_doesnt_exist():
    source = _get_image('woowoo.spoopy.com/woo:latest')
    with pytest.raises(ImageNotFoundError) as excinfo:
        main(('--source', source.uri))
    assert f'The image {source.uri} was not found' in str(excinfo.value)


def test_invalid_image_name():
    fake_invalid_image_name = 'lol'
    with pytest.raises(ValueError) as excinfo:
        main(('--source', fake_invalid_image_name))
    msg = str(excinfo.value)
    assert f'Image uri {fake_invalid_image_name} is malformed' in msg


@pytest.fixture
def fake_docker_comparison(monkeypatch):
    images = {
        'source': {
            'history': 'RUN apt-get install -y app\n',
            'packages': 'ii app 1.0 amd64 installed\n',
            'manual': 'app\n',
            'automatic': 'libc6\n',
            'lists_hash': 'a' * 64,
        },
        'target': {
            'history': 'RUN apt-get install -y app\n',
            'packages': 'ii app 1.0 amd64 installed\n',
            'manual': 'app\n',
            'automatic': 'libc6\n',
            'lists_hash': 'a' * 64,
        },
    }
    commands = []

    def fake_check_output(command, encoding=None):
        commands.append(command)
        if command[:2] in (('docker', 'inspect'), ('docker', 'pull')):
            return ''
        if command[:2] == ('docker', 'history'):
            image_name = command[-1].rsplit(':', 1)[-1]
            return images[image_name]['history']
        if command[:2] == ('docker', 'run'):
            image_name = command[5].rsplit(':', 1)[-1]
            image_command = command[6:]
            if image_command == ('dpkg', '-l'):
                return images[image_name]['packages']
            if image_command == ('apt-mark', 'showmanual'):
                return images[image_name]['manual']
            if image_command == ('apt-mark', 'showauto'):
                return images[image_name]['automatic']
            if image_command[:2] == ('bash', '-c'):
                return f"{images[image_name]['lists_hash']}  -\n"
        raise AssertionError(f'Unexpected Docker command: {command}')

    monkeypatch.setattr(subprocess, 'check_output', fake_check_output)
    return images, commands


def test_equal_apt_mark_sets_do_not_republish_an_unchanged_image(
    capsys,
    fake_docker_comparison,
):
    images, commands = fake_docker_comparison
    images['source']['manual'] = 'app\nlibfoo\n'
    images['target']['manual'] = 'libfoo\napp\n'

    main((
        '--source', 'registry.example.com/jenkins-executor:source',
        '--target', 'registry.example.com/jenkins-executor:target',
        '--dry-run',
        '--compare-apt-marks',
    ))

    out, _ = capsys.readouterr()
    assert 'Image has NOT changed. Keeping the old target.' in out
    assert 'Tagging image' not in out
    assert sum('apt-mark' in command for command in commands) == 4


def test_apt_mark_only_change_pushes_the_target(
    capsys,
    fake_docker_comparison,
):
    images, commands = fake_docker_comparison
    images['source']['manual'] = 'app\nlibfoo\n'
    images['source']['automatic'] = 'libc6\n'
    images['target']['manual'] = 'app\n'
    images['target']['automatic'] = 'libc6\nlibfoo\n'

    main((
        '--source', 'registry.example.com/jenkins-executor:source',
        '--target', 'registry.example.com/jenkins-executor:target',
        '--dry-run',
        '--compare-apt-marks',
    ))

    out, _ = capsys.readouterr()
    assert 'Image has changed. Pushing a new image.' in out
    assert 'Image was not actually pushed since this is a dry run' in out
    assert sum('apt-mark' in command for command in commands) == 4


def test_automatic_apt_mark_only_change_pushes_the_target(
    capsys,
    fake_docker_comparison,
):
    images, commands = fake_docker_comparison
    images["source"]["automatic"] = "libc6\nlibfoo\n"
    images["target"]["automatic"] = "libc6\n"

    main((
        "--source", "registry.example.com/jenkins-executor:source",
        "--target", "registry.example.com/jenkins-executor:target",
        "--dry-run",
        "--compare-apt-marks",
    ))

    out, _ = capsys.readouterr()
    assert "Image has changed. Pushing a new image." in out
    assert "Image was not actually pushed since this is a dry run" in out
    assert sum("apt-mark" in command for command in commands) == 4


def test_installed_package_change_still_pushes_the_target(
    capsys,
    fake_docker_comparison,
):
    images, commands = fake_docker_comparison
    images['source']['packages'] += 'ii libfoo 1.0 amd64 installed\n'

    main((
        '--source', 'registry.example.com/jenkins-executor:source',
        '--target', 'registry.example.com/jenkins-executor:target',
        '--dry-run',
        '--compare-apt-marks',
    ))

    out, _ = capsys.readouterr()
    assert 'Image has changed. Pushing a new image.' in out
    assert not any('apt-mark' in command for command in commands)


def test_apt_marks_are_ignored_without_the_opt_in(
    capsys,
    fake_docker_comparison,
):
    images, commands = fake_docker_comparison
    images['source']['manual'] = 'app\nlibfoo\n'
    images['target']['manual'] = 'app\n'

    main((
        '--source', 'registry.example.com/jenkins-executor:source',
        '--target', 'registry.example.com/jenkins-executor:target',
        '--dry-run',
    ))

    out, _ = capsys.readouterr()
    assert 'Image has NOT changed. Keeping the old target.' in out
    assert not any('apt-mark' in command for command in commands)


def test_apt_list_only_change_pushes_the_target(
    capsys,
    fake_docker_comparison,
):
    images, commands = fake_docker_comparison
    images["source"]["lists_hash"] = "b" * 64

    main((
        "--source", "registry.example.com/jenkins-executor:source",
        "--target", "registry.example.com/jenkins-executor:target",
        "--dry-run",
        "--compare-apt-lists",
    ))

    out, _ = capsys.readouterr()
    assert "Image has changed. Pushing a new image." in out
    assert not any("apt-mark" in command for command in commands)
    assert sum(command[6:8] == ("bash", "-c") for command in commands) == 2


def test_apt_lists_are_ignored_without_the_opt_in(
    capsys,
    fake_docker_comparison,
):
    images, commands = fake_docker_comparison
    images["source"]["lists_hash"] = "b" * 64

    main((
        "--source", "registry.example.com/jenkins-executor:source",
        "--target", "registry.example.com/jenkins-executor:target",
        "--dry-run",
    ))

    out, _ = capsys.readouterr()
    assert "Image has NOT changed. Keeping the old target." in out
    assert not any(command[6:8] == ("bash", "-c") for command in commands)


def test_matching_apt_marks_and_lists_keep_the_unchanged_target(
    capsys,
    fake_docker_comparison,
):
    _, commands = fake_docker_comparison

    main((
        "--source", "registry.example.com/jenkins-executor:source",
        "--target", "registry.example.com/jenkins-executor:target",
        "--dry-run",
        "--compare-apt-marks",
        "--compare-apt-lists",
    ))

    out, _ = capsys.readouterr()
    assert "Image has NOT changed. Keeping the old target." in out
    assert "Tagging image" not in out
    assert sum("apt-mark" in command for command in commands) == 4
    assert sum(command[6:8] == ("bash", "-c") for command in commands) == 2


def test_apt_list_only_change_works_with_unreadable_partial_directory(
    apt_index_images,
):
    target_image, source_image = apt_index_images

    assert _get_image_key(source_image) == _get_image_key(target_image)
    assert _run_in_image(
        source_image,
        (
            "bash",
            "-c",
            "test ! -r /var/lib/apt/lists/partial && "
            "test -r /var/lib/apt/lists/yelp_InRelease",
        ),
    ) == ""
    assert _has_image_changed(
        source_image,
        target_image,
        compare_apt_lists=True,
    )


@pytest.mark.parametrize(
    ("local_image_id", "expected_match"),
    (
        ("sha256:config", True),
        ("sha256:manifest", True),
        ("sha256:other", False),
    ),
)
def test_local_image_identity_matches_config_or_manifest_digest(
    monkeypatch,
    local_image_id,
    expected_match,
):
    manifest = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.manifest.v1+json",
        "config": {"digest": "sha256:config"},
    }
    response = BytesIO(json.dumps(manifest).encode())
    response.headers = {"Docker-Content-Digest": "sha256:manifest"}
    local_image = Image(
        host="registry.example.com",
        name="team/app",
        tag="local",
        uri="registry.example.com/team/app:local",
    )
    registry_image = Image(
        host="registry.example.com",
        name="team/app",
        tag="latest",
        uri="registry.example.com/team/app:latest",
    )
    monkeypatch.setattr(
        "testing.helpers.inspect_image",
        lambda image_uri: {"Id": local_image_id, "Config": {}},
    )
    monkeypatch.setattr(
        "testing.helpers.get_manifest_response",
        lambda image: response,
    )

    assert (
        is_local_image_the_same_on_registry(local_image, registry_image)
        is expected_match
    )
