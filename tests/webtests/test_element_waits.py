"""Exercise the Selenium waits without starting a browser."""

from unittest.mock import Mock, PropertyMock

import pytest
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By

from zoom.testing.webtest import WebdriverTestPrimitives


@pytest.fixture
def webtest():
    test = WebdriverTestPrimitives()
    test.driver = Mock()
    return test


@pytest.mark.parametrize('target, locator', [
    ('css=#edit-modal .save', (By.CSS_SELECTOR, '#edit-modal .save')),
    ('id=edit-modal', (By.ID, 'edit-modal')),
    ('name=save', (By.NAME, 'save')),
    ('xpath=//button[@name="save"]', (By.XPATH, '//button[@name="save"]')),
    ('//button', (By.XPATH, '//button')),
    ('link=Edit', (By.LINK_TEXT, 'Edit')),
])
def test_wait_locator(webtest, target, locator):
    element = Mock()
    element.is_displayed.return_value = True
    webtest.driver.find_elements.return_value = [element]

    assert webtest.wait_for_el_displayed(target) is element
    webtest.driver.find_elements.assert_called_once_with(*locator)


def test_invalid_wait_locator(webtest):
    with pytest.raises(ValueError, match='Invalid wait locator'):
        webtest.wait_for_el_displayed('edit-modal')
    webtest.driver.find_elements.assert_not_called()


def test_wait_for_displayed_retries_stale_element(webtest):
    stale = Mock()
    stale.is_displayed.side_effect = StaleElementReferenceException
    replacement = Mock()
    replacement.is_displayed.return_value = True
    webtest.driver.find_elements.side_effect = [[stale], [replacement]]

    assert webtest.wait_for_el_displayed('id=edit-modal') is replacement


def test_wait_for_hidden_requires_element_to_exist(webtest):
    element = Mock()
    element.is_displayed.return_value = False
    webtest.driver.find_elements.side_effect = [[], [element]]

    assert webtest.wait_for_el_hidden('id=edit-modal') is element


def test_wait_for_disappear_requires_element_to_be_removed(webtest):
    element = Mock()
    element.is_displayed.return_value = False
    webtest.driver.find_elements.side_effect = [[element], []]

    assert webtest.wait_for_el_disappear('id=edit-modal') is True
    assert webtest.driver.find_elements.call_count == 2


def test_wait_for_enabled_does_not_require_visibility(webtest):
    element = Mock()
    element.is_displayed.return_value = False
    element.is_enabled.side_effect = [False, True]
    webtest.driver.find_elements.return_value = [element]

    assert webtest.wait_for_el_enabled('name=save') is element
    assert element.is_enabled.call_count == 2


def test_wait_for_text_retries_until_rendered_text_contains_substring(webtest):
    element = Mock()
    type(element).text = PropertyMock(side_effect=['Saving…', 'Changes saved.'])
    webtest.driver.find_elements.return_value = [element]

    assert webtest.wait_for_el_text('id=save-status', 'saved') is element
    assert webtest.driver.find_elements.call_count == 2


def test_wait_for_clickable_requires_visibility_and_enabled_state(webtest):
    element = Mock()
    element.is_displayed.side_effect = [False, True, True]
    element.is_enabled.side_effect = [False, True]
    webtest.driver.find_elements.return_value = [element]

    assert webtest.wait_for_el_clickable('name=save') is element
    assert webtest.driver.find_elements.call_count == 3
    element.click.assert_not_called()


def test_wait_for_text_timeout_reports_expected_text(webtest):
    element = Mock(text='Saving…')
    webtest.driver.find_elements.return_value = [element]

    with pytest.raises(TimeoutException, match="'id=save-status'.*containing 'saved'"):
        webtest.wait_for_el_text('id=save-status', 'saved', max_count=0)


def test_wait_timeout_reports_locator_and_state(webtest):
    webtest.driver.find_elements.return_value = []

    with pytest.raises(TimeoutException, match="waiting for 'id=edit-modal' to be hidden"):
        webtest.wait_for_el_hidden('id=edit-modal', max_count=0)
