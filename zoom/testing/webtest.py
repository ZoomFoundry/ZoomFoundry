
# -*- coding: utf-8 -*-

"""
    web tests

    Common functions and classes for WebDriver based system tests

    Note:
        Requires Python packages that are not included in the
        main requirements.txt file.  To run these types of tests
        you'll need to install the packages listed in
        zoom/tests/requirements.txt

"""
# pragma: no cover

import logging
import os
import unittest

from selenium import webdriver
from selenium.common.exceptions import (
    NoSuchElementException, StaleElementReferenceException, TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.remote.remote_connection import LOGGER
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as expected
from zoom.testing.common import get_output_path


LOGGER.setLevel(logging.WARNING)

target_cache = {}

class WebdriverTestPrimitives(unittest.TestCase):
    """Webdriver Test Primitives"""

    url = 'http://localhost'
    headless = True
    size = (1024, 768)
    logger = logging.getLogger(__name__)
    path = '.'
    wait_time = int(os.environ.get('ZOOM_TEST_WAIT_TIME', '1'))

    driver_name = os.environ.get('ZOOM_TEST_DRIVER', 'chrome')

    def setUp(self):
        easyprocess_logger = logging.getLogger('easyprocess')
        easyprocess_logger.setLevel(logging.WARNING)
        urllib3_logger = logging.getLogger('urllib3')
        urllib3_logger.setLevel(logging.WARNING)

        self.driver = self.get_driver()

    def tearDown(self):
        if self.driver_name == 'phantomjs':
            del self.driver
        else:
            self.driver.quit()
            del self.driver

    def check_for_errors(self, text):
        pass

    def get_driver(self):

        driver_name = self.driver_name

        if driver_name == 'chrome':
            chrome_options = Options()
            if self.headless:
                chrome_options.add_argument('--headless')
                chrome_options.add_argument('--no-sandbox')

                # https://stackoverflow.com/a/26283818/1689770
                chrome_options.add_argument("--start-maximized")

                # https://stackoverflow.com/a/43840128/1689770
                chrome_options.add_argument("--enable-automation")

                # https://stackoverflow.com/a/43840128/1689770
                chrome_options.add_argument("--disable-infobars")

                # https://stackoverflow.com/a/50725918/1689770
                chrome_options.add_argument("--disable-dev-shm-usage")

                # https://stackoverflow.com/a/49123152/1689770
                chrome_options.add_argument("--disable-browser-side-navigation")

                # https://stackoverflow.com/questions/51959986/how-to-solve-selenium-chromedriver-timed-out-receiving-message-from-renderer-exc
                chrome_options.add_argument("--disable-gpu")

            chrome_options.add_experimental_option('prefs', {
                'credentials_enable_service': False,
                'profile': {
                    'password_manager_enabled': False
                }
            })
            driver = webdriver.Chrome(options=chrome_options)
            driver.set_window_size(*self.size)
            driver.implicitly_wait(self.wait_time)

        elif driver_name == 'firefox':
            firefox_options = FirefoxOptions()
            if self.headless:
                firefox_options.headless = True
            driver = webdriver.Firefox(options=firefox_options)
            driver.set_window_size(*self.size)
            driver.implicitly_wait(self.wait_time)

        elif driver_name == 'phantomjs':
            driver = webdriver.PhantomJS()

        return driver

    def get(self, url):
        target = self.url + url
        logger = logging.getLogger(__name__)
        logger.debug('getting: %r', target)
        self.driver.get(target)

    def find(self, target):
        """find an element in the page"""

        def find(method, target):
            return wait.until(present((method, target)), self.wait_time)

        def try_method(method, target):
            try:
                logger.debug('trying method %s(%r)', method, target)
                result = find(method, target)
                if result:
                    logger.debug('method %s worked!', method)
                    return result
            except NoSuchElementException:
                return False

            except TimeoutException:
                return False

        driver = self.driver
        wait = WebDriverWait(driver, self.wait_time)
        present = expected.presence_of_element_located

        logger = logging.getLogger(__name__)
        logger.debug('finding element: %r', target)

        if target in target_cache:
            target = target_cache[target]

        if target.startswith('link='):
            try:
                result = find(By.LINK_TEXT, target[5:])
                logger.debug('going with %r: %r', target, result)
                return result
            except NoSuchElementException:
                # try lowercase version of link, to work around text-transform bug
                result = find(By.LINK_TEXT, target[5:].lower())
                target_cache[target] = 'link=' + target[5:].lower()
                msg = '   label %s is being cached as %s'
                logger.info(msg, target, target_cache[target])
                return result

        elif target.startswith('//'):
            return find(By.XPATH, target)

        elif target.startswith('xpath='):
            return find(By.XPATH, target[6:])

        elif target.startswith('css='):
            return find(By.CSS_SELECTOR, target[4:])

        elif target.startswith('id='):
            return find(By.ID, target[3:])

        elif target.startswith('name='):
            return find(By.NAME, target[5:])

        direct = (
            try_method(By.NAME, target)
            or try_method(By.ID, target)
            or try_method(By.LINK_TEXT, target)
            or try_method(By.LINK_TEXT, target.lower())
        )

        if direct:
            logger.debug('found %r: %r', target, direct)
            return direct

        self.save_artifacts()
        raise Exception('Don\'t know how to find %s' % target)

    def type(self, target, text):
        try:
            element = self.find(target)
            element.click()
            element.clear()
            element.send_keys(text)
        except:
            self.save_artifacts()
            raise

    def select(self, target, value):
        try:
            element = self.find(target)
            select = Select(element)
            select.select_by_value(value)
        except:
            self.save_artifacts()
            raise

    def fill(self, values):
        for name, value in values.items():
            element = self.find(name)
            if element.tag_name == 'select':
                self.select(name, value)
            else:
                self.type(name, value)

    def click(self, target):
        try:
            self.find(target).click()
        except WebDriverException:
            self.save_artifacts()
            raise

    def click_and_wait(self, target):
        self.find(target).click()

    def click_link(self, target):
        self.find('link=' + target).click()

    def _wait_until(self, target, state, timeout, matches=None):
        """Poll for the requested state.

        For a bare target, try name, ID, link text, then lowercase link text.
        For link=, try lowercase text only if it differs and the exact text has no match.

        Timeout is the explicit polling budget in seconds (None uses
        self.wait_time), not a hard browser command deadline. Implicit waits
        are disabled during polling.
        """
        methods = {
            'css': By.CSS_SELECTOR,
            'id': By.ID,
            'name': By.NAME,
            'xpath': By.XPATH,
            'link': By.LINK_TEXT,
        }
        prefix, separator, value = target.partition('=')
        if target.startswith('//'):
            locators = ((By.XPATH, target),)
        elif separator and prefix in methods:
            if not value.strip():
                raise ValueError(f'Invalid wait locator {target!r}; {prefix}= requires a value')
            locators = ((methods[prefix], value),)
            if prefix == 'link' and value != value.lower():
                locators += ((By.LINK_TEXT, value.lower()),)
        else:
            locators = (
                (By.NAME, target),
                (By.ID, target),
                (By.LINK_TEXT, target),
                (By.LINK_TEXT, target.lower()),
            )

        def condition(driver):
            for locator in locators:
                elements = driver.find_elements(*locator)
                if elements:
                    element = elements[0]
                    return element if matches is not None and matches(element) else False
            return matches is None

        driver = self.driver
        wait = WebDriverWait(
            driver, self.wait_time if timeout is None else timeout, poll_frequency=0.5,
            ignored_exceptions=(StaleElementReferenceException,),
        )
        implicit_wait = driver.timeouts.implicit_wait
        if implicit_wait:
            driver.implicitly_wait(0)
        try:
            return wait.until(condition, f'Timed out waiting for {target!r} to be {state}')
        finally:
            if implicit_wait:
                driver.implicitly_wait(implicit_wait)

    def wait_until_visible(self, target, timeout=None):
        """Return the element when visible, or raise TimeoutException."""
        return self._wait_until(target, 'visible', timeout, lambda el: el.is_displayed())

    def wait_until_hidden(self, target, timeout=None):
        """Return the element when present but invisible, or raise TimeoutException."""
        return self._wait_until(target, 'hidden', timeout, lambda el: not el.is_displayed())

    def wait_until_absent(self, target, timeout=None):
        """Return True when no element matches, or raise TimeoutException."""
        return self._wait_until(target, 'absent from the DOM', timeout)

    def wait_until_enabled(self, target, timeout=None):
        """Return the element when enabled, or raise TimeoutException."""
        return self._wait_until(target, 'enabled', timeout, lambda el: el.is_enabled())

    def wait_until_text_contains(self, target, text, timeout=None):
        """Return the element when its rendered text contains the given substring."""
        return self._wait_until(
            target, f'displaying text containing {text!r}', timeout,
            lambda el: text in el.text,
        )

    def wait_until_clickable(self, target, timeout=None):
        """Return the element when visible and enabled, or raise TimeoutException.

        This does not check whether another element covers it.
        """
        return self._wait_until(
            target, 'clickable (visible and enabled)', timeout,
            lambda el: el.is_displayed() and el.is_enabled(),
        )

    def chosen(self, chosen_field, values):
        logger = logging.getLogger(__name__)
        logger.debug('called chosen: %r %r', chosen_field, values)

        chosen = self.driver.find_element(By.ID, chosen_field + '_chosen')
        chosen.click() # populates the results list
        logger.debug('chosen object: %r', chosen)
        results = chosen.find_elements(By.CSS_SELECTOR, ".chosen-results li")

        logger.debug('chosen results: %r', results)

        for value in values:
            logger.debug('possible value: %r', value)
            found = False
            for result in results:
                logger.debug('possible result: %r', result.text)
                if result.text == value:
                    logger.debug('matched: %r', result.text)
                    found = True
                    break
            if found:
                chosen.find_element(By.CSS_SELECTOR, 'input').click()
                result.click()

    def contains(self, text):
        try:
            wait = WebDriverWait(self.driver, timeout=self.wait_time)
            # Wait until the text is present in the page source
            return wait.until(lambda driver: text in driver.page_source)
        except TimeoutException:
            return False

    def assertContains(self, text):
        if not self.contains(text):
            self.save_artifacts()
            msg = 'page does not contain {!r}'.format(text)
            raise self.failureException(msg)

    def assertNotContains(self, text):
        if self.contains(text):
            self.save_artifacts()
            msg = 'page contains {!r}'.format(text)
            raise self.failureException(msg)

    def assertDoesNotContain(self, text):
        return self.assertNotContains(text)

    @property
    def page_source(self):
        return self.driver.page_source

    def save_artifacts(self):
        """Save artifacts of current state"""
        self.save_content()
        self.save_screenshot()

    def save_content(self, filename=None):
        """Save page content to a file

        If filename is provided, the page content will be saved to that
        location.  If not the content will be saved to the artifacts
        directory in a filename starting with the test name, and ending
        with "-content.html".

        This function can be called anytime you wish to save the content
        of the current page.  It is called automatically whenever a
        test fails due to missing content.
        """
        if filename is None:

            join = os.path.join
            test_output_directory = get_output_path()
            if not os.path.isdir(test_output_directory):
                os.mkdir(test_output_directory)

            test_name = unittest.TestCase.id(self)
            filename = join(
                test_output_directory,
                '%s-content.html' % test_name
            )

        print('saving content to %s' % filename)
        with open(filename, 'w') as f:
            f.write(self.driver.page_source)

    def save_screenshot(self, filename=None):
        """Save screenshot image to a file

        If filename is provided, the screenshot will be saved to that
        location.  If not the screenshot will be saved to the artifacts
        directory in a filename starting with the test name, and ending
        with "-screenshot.png".

        This function can be called anytime to save a screenshot
        of the current page.  It is called automatically whenever a
        test fails due to missing content.
        """
        if filename is None:

            join = os.path.join
            test_output_directory = get_output_path()
            if not os.path.isdir(test_output_directory):
                os.mkdir(test_output_directory)

            test_name = unittest.TestCase.id(self)
            filename = join(
                test_output_directory,
                '%s-screenshot.png' % test_name
            )

        print('saving screenshot to %s' % filename)
        self.driver.save_screenshot(filename)


class WebdriverTestCase(WebdriverTestPrimitives):
    """Webdriver Test Base Class"""

    headless = os.environ.get('ZOOM_TEST_HEADLESS', True) != 'False'
    url = os.environ.get('ZOOM_TEST_URL', 'http://localhost:8000')
    credentials = {
        'admin': 'admin',
        'user': 'user',
    }

    def login(self, username, password):
        self.get('/login')
        self.type('username', username)
        self.type('password', password)
        self.click('login_button')

    def logout(self):
        self.get('/logout')

    def as_user(self, username):
        if username in self.credentials:
            self.logout()
            self.login(username, self.credentials[username])
        else:
            raise Exception('test username {!r} unknown'.format(username))


class AdminTestCase(WebdriverTestCase):
    """Webdriver Test Base Classe that runs tests as admin"""

    def setUp(self):
        WebdriverTestCase.setUp(self)
        self.as_user('admin')

    def tearDown(self):
        self.logout()
        WebdriverTestCase.tearDown(self)
