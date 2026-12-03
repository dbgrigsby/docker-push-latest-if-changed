import json
import os
import random
import string
import subprocess
import time
import urllib.request

import pytest
from ephemeral_port_reserve import reserve

from testing.helpers import inspect_image


DOCKER_REGISTRY_IMAGE = 'registry:2'
TESTING_IMAGES_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..', 'testing', 'dockerfiles')
)


@pytest.fixture
def fake_docker_registry():
    port = reserve()
    fake_registry_name = _get_name_with_random_suffix('registry_testing')
    run_registry_command = (
        'docker',
        'run',
        '-d',
        '-p',
        f'127.0.0.1:{port}:5000',
        '--rm',
        '--name',
        fake_registry_name,
        DOCKER_REGISTRY_IMAGE,
    )
    subprocess.check_call(run_registry_command)
    registry_uri = f'127.0.0.1:{port}'
    _wait_for_registry(registry_uri)
    yield registry_uri
    subprocess.check_call(('docker', 'rm', '-f', fake_registry_name))


@pytest.fixture(scope='session')
def fake_image_foo_name():
    image_name = _build_testing_image('foo')
    yield image_name
    _delete_image(image_name)


@pytest.fixture(scope='session')
def fake_image_bar_name():
    image_name = _build_testing_image('bar')
    yield image_name
    _delete_image(image_name)


@pytest.fixture
def apt_index_images(tmp_path):
    base_image = _build_testing_image("apt_index", with_no_cache=True)
    image_names = []
    container_ids = []
    try:
        for index_version in ("target", "source"):
            index_path = tmp_path / f"{index_version}_InRelease"
            index_path.write_text(f"Packages: apt-index-{index_version}\n")
            index_path.chmod(0o644)
            container_id = subprocess.check_output(
                ("docker", "create", base_image),
                encoding="utf-8",
            )
            container_id = container_id.strip()
            container_ids.append(container_id)
            subprocess.check_call((
                "docker",
                "cp",
                str(index_path),
                f"{container_id}:/var/lib/apt/lists/yelp_InRelease",
            ))
            image_name = _get_name_with_random_suffix("apt_index")
            subprocess.check_call(
                ("docker", "commit", container_id, image_name)
            )
            image_names.append(image_name)
            subprocess.check_call(("docker", "rm", container_id))
            container_ids.remove(container_id)
        yield tuple(image_names)
    finally:
        for container_id in container_ids:
            subprocess.call(
                ("docker", "rm", "--force", container_id),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        for image_name in image_names:
            _delete_image(image_name)
        _delete_image(base_image)


@pytest.fixture
def dummy_deb_nginx():
    image_name = _build_testing_image('dummy_deb_nginx')
    port = reserve()
    dummy_deb_nginx_name = _get_name_with_random_suffix('dummy_deb_nginx')
    run_dummy_deb_nginx_command = (
        'docker',
        'run',
        '-d',
        '-p',
        f'127.0.0.1:{port}:80',
        '--rm',
        '--name',
        dummy_deb_nginx_name,
        image_name
    )
    subprocess.check_call(run_dummy_deb_nginx_command)
    image_ip = inspect_image(dummy_deb_nginx_name)[
        'NetworkSettings']['Networks']['bridge']['IPAddress']
    yield (dummy_deb_nginx_name, image_ip)
    _delete_image(image_name)


@pytest.fixture
def fake_baz_dummy_deb_images(dummy_deb_nginx):
    nginx_name, nginx_ip = dummy_deb_nginx
    baz_dummy_deb_image_name = _build_testing_image(
        'baz',
        build_arguments={'NGINX_IP': nginx_ip},
        with_no_cache=True
    )
    subprocess.check_call(('docker', 'stop', nginx_name))
    baz_no_dummy_deb_image_name = _build_testing_image(
        'baz',
        build_arguments={'NGINX_IP': nginx_ip},
        with_no_cache=True,
    )
    yield baz_dummy_deb_image_name, baz_no_dummy_deb_image_name
    _delete_image(baz_dummy_deb_image_name)
    _delete_image(baz_no_dummy_deb_image_name)


def _get_name_with_random_suffix(name):
    return '{}_{}'.format(
        name,
        ''.join(random.choices(string.ascii_lowercase + string.digits, k=6)),
    )


def _wait_for_registry(registry_uri):
    check_attempts = 10
    current_attempt = 0
    catalog_uri = f'http://{registry_uri}/v2/_catalog'
    while current_attempt < check_attempts:
        current_attempt += 1
        try:
            response = urllib.request.urlopen(catalog_uri).read()
            assert {"repositories": []} == json.loads(response)
        except Exception:
            if current_attempt >= check_attempts:
                raise
            else:
                time.sleep(0.5)


def _build_testing_image(
    image_name,
    build_arguments=None,
    with_no_cache=False,
):
    randomized_image_name = _get_name_with_random_suffix(image_name)
    dockerfile_path = f'{TESTING_IMAGES_PATH}/{image_name}'
    build_command = [
        "docker",
        "buildx",
        "build",
        "--provenance=false",
        "--load",
        "--tag",
        randomized_image_name,
    ]
    if with_no_cache:
        build_command.append("--no-cache")
    if build_arguments:
        for arg, value in build_arguments.items():
            build_command.extend(("--build-arg", f"{arg}={value}"))
    build_command.append(dockerfile_path)
    subprocess.check_call(tuple(build_command))
    return randomized_image_name


def _delete_image(image_tag):
    image_id = inspect_image(image_tag)['Id']
    subprocess.check_call(('docker', 'rmi', '-f', image_id))
