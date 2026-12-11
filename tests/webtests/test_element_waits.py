"""Exercise the Selenium waits without starting a browser."""

from itertools import count
from unittest.mock import Mock, PropertyMock, call

import pytest
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By

from zoom.testing.webtest import WebdriverTestPrimitives


@pytest.fixture
def webtest():
    test = WebdriverTestPrimitives()
    test.driver = Mock()
    test.driver.timeouts.implicit_wait = 0
    test.wait_time = 5
    return test


@pytest.fixture
def instant_wait(monkeypatch):
    clock = Mock()
    clock.monotonic.side_effect = count()
    monkeypatch.setattr('selenium.webdriver.support.wait.time', clock)


@pytest.mark.parametrize('found', [True, False], ids=['success', 'timeout'])
def test_wait_restores_driver_implicit_wait(webtest, instant_wait, found):
    driver = webtest.driver
    original_implicit_wait = 1.75
    driver.timeouts.implicit_wait = original_implicit_wait
    element = Mock()
    element.is_displayed.return_value = True
    driver.find_elements.return_value = [element] if found else []

    if found:
        assert webtest.wait_until_visible('id=edit-modal', timeout=0) is element
    else:
        with pytest.raises(TimeoutException, match="waiting for 'id=edit-modal' to be visible"):
            webtest.wait_until_visible('id=edit-modal', timeout=0)

    assert driver.mock_calls == [
        call.implicitly_wait(0),
        call.find_elements(By.ID, 'edit-modal'),
        call.implicitly_wait(original_implicit_wait),
    ]


@pytest.mark.parametrize('target, locator', [
    ('css=#edit-modal .save', (By.CSS_SELECTOR, '#edit-modal .save')),
    ('id=edit-modal', (By.ID, 'edit-modal')),
    ('name=save', (By.NAME, 'save')),
    ('xpath=//button[@name="save"]', (By.XPATH, '//button[@name="save"]')),
    ('//button', (By.XPATH, '//button')),
    ('link=Edit', (By.LINK_TEXT, 'Edit')),
])
def test_wait_until_visible_accepts_explicit_locators(webtest, target, locator):
    element = Mock()
    element.is_displayed.return_value = True
    webtest.driver.find_elements.return_value = [element]

    assert webtest.wait_until_visible(target=target) is element
    webtest.driver.find_elements.assert_called_once_with(*locator)


def test_wait_explicit_link_falls_back_to_lowercase_on_miss(webtest, instant_wait):
    element = Mock()
    element.is_displayed.return_value = True
    webtest.driver.find_elements.side_effect = [[], [element]]

    assert webtest.wait_until_visible('link=Edit Modal', timeout=0) is element
    assert webtest.driver.find_elements.call_args_list == [
        call(By.LINK_TEXT, 'Edit Modal'),
        call(By.LINK_TEXT, 'edit modal'),
    ]


@pytest.mark.parametrize('text, found', [
    ('Edit Modal', True),
    ('edit modal', False),
], ids=['exact-match-is-hidden', 'already-lowercase'])
def test_wait_explicit_link_skips_lowercase_fallback(webtest, instant_wait, text, found):
    element = Mock()
    element.is_displayed.return_value = False
    webtest.driver.find_elements.return_value = [element] if found else []

    with pytest.raises(TimeoutException):
        webtest.wait_until_visible(f'link={text}', timeout=0)

    webtest.driver.find_elements.assert_called_once_with(By.LINK_TEXT, text)


@pytest.mark.parametrize('match_index', [0, 1, 2, 3], ids=[
    'name', 'id', 'link-text', 'lowercase-link-text',
])
def test_wait_until_visible_uses_find_order_for_bare_targets(webtest, match_index):
    element = Mock()
    element.is_displayed.return_value = True
    webtest.driver.find_elements.side_effect = [[]] * match_index + [[element]]

    assert webtest.wait_until_visible(target='Edit Modal') is element
    assert webtest.driver.find_elements.call_args_list == [
        call(By.NAME, 'Edit Modal'),
        call(By.ID, 'Edit Modal'),
        call(By.LINK_TEXT, 'Edit Modal'),
        call(By.LINK_TEXT, 'edit modal'),
    ][:match_index + 1]


def test_wait_rejects_empty_explicit_locator(webtest):
    webtest.driver.timeouts.implicit_wait = 1.75
    with pytest.raises(ValueError, match="Invalid wait locator.*'id='"):
        webtest.wait_until_visible(target='id=')
    webtest.driver.find_elements.assert_not_called()
    webtest.driver.implicitly_wait.assert_not_called()


def test_wait_until_visible_retries_stale_element(webtest):
    stale = Mock()
    stale.is_displayed.side_effect = StaleElementReferenceException
    replacement = Mock()
    replacement.is_displayed.return_value = True
    webtest.driver.find_elements.side_effect = [[stale], [replacement]]

    assert webtest.wait_until_visible(target='id=edit-modal') is replacement


def test_wait_until_hidden_requires_element_to_exist(webtest):
    element = Mock()
    element.is_displayed.return_value = False
    webtest.driver.find_elements.side_effect = [[], [element]]

    assert webtest.wait_until_hidden(target='id=edit-modal') is element


def test_wait_until_absent_requires_element_to_be_removed(webtest):
    element = Mock()
    element.is_displayed.return_value = False
    webtest.driver.find_elements.side_effect = [[element], []]

    assert webtest.wait_until_absent(target='id=edit-modal') is True
    assert webtest.driver.find_elements.call_count == 2


def test_wait_until_absent_succeeds_when_never_present(webtest):
    webtest.driver.find_elements.return_value = []

    assert webtest.wait_until_absent(target='id=edit-modal', timeout=0) is True
    webtest.driver.find_elements.assert_called_once_with(By.ID, 'edit-modal')
    webtest.driver.implicitly_wait.assert_not_called()


def test_wait_until_enabled_does_not_require_visibility(webtest):
    element = Mock()
    element.is_displayed.return_value = False
    element.is_enabled.side_effect = [False, True]
    webtest.driver.find_elements.return_value = [element]

    assert webtest.wait_until_enabled(target='name=save') is element
    assert element.is_enabled.call_count == 2


def test_wait_until_text_contains_retries_until_rendered_text_contains_substring(webtest):
    element = Mock()
    type(element).text = PropertyMock(side_effect=['Saving…', 'Changes saved.'])
    webtest.driver.find_elements.return_value = [element]

    assert webtest.wait_until_text_contains(target='id=save-status', text='saved') is element
    assert webtest.driver.find_elements.call_count == 2


def test_wait_until_clickable_requires_visibility_and_enabled_state(webtest):
    element = Mock()
    element.is_displayed.side_effect = [False, True, True]
    element.is_enabled.side_effect = [False, True]
    webtest.driver.find_elements.return_value = [element]

    assert webtest.wait_until_clickable(target='name=save') is element
    assert webtest.driver.find_elements.call_count == 3
    element.click.assert_not_called()


def test_wait_until_text_contains_timeout_reports_expected_text(webtest):
    element = Mock(text='Saving…')
    webtest.driver.find_elements.return_value = [element]

    with pytest.raises(TimeoutException, match="'id=save-status'.*containing 'saved'"):
        webtest.wait_until_text_contains(target='id=save-status', text='saved', timeout=0)


def test_wait_timeout_reports_locator_and_state(webtest):
    webtest.driver.find_elements.return_value = []

    with pytest.raises(TimeoutException, match="waiting for 'id=edit-modal' to be hidden"):
        webtest.wait_until_hidden(target='id=edit-modal', timeout=0)


@pytest.mark.parametrize('helper, extra', [
    ('wait_until_visible', {}),
    ('wait_until_hidden', {}),
    ('wait_until_absent', {}),
    ('wait_until_enabled', {}),
    ('wait_until_text_contains', {'text': 'saved'}),
    ('wait_until_clickable', {}),
])
@pytest.mark.parametrize('options, expected_seconds', [
    ({}, 5),
    ({'timeout': None}, 5),
    ({'timeout': 2.75}, 2.75),
    ({'timeout': 0}, 0),
], ids=['default', 'none', 'override', 'zero'])
def test_wait_forwards_timeout_in_seconds(webtest, monkeypatch, helper, extra,
                                          options, expected_seconds):
    wait_constructor = Mock()
    monkeypatch.setattr('zoom.testing.webtest.WebDriverWait', wait_constructor)

    getattr(webtest, helper)(target='id=save', **extra, **options)

    wait_constructor.assert_called_once()
    args, kwargs = wait_constructor.call_args
    actual_seconds = args[1] if len(args) > 1 else kwargs['timeout']
    assert actual_seconds == expected_seconds
