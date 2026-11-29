#!/usr/bin/env python3
"""Sitemap discovery asks the WordPress sitemap paths only when robots.txt and the generic paths gave none.

Some hosts' firewalls treat a /wp-* request to a site that is not WordPress as a scan and deny the client
for a while, so asking those paths first failed the first pages of a capture.
"""
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import sitemap  # noqa: E402

URLSET = b'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://site.test/a</loc></url></urlset>'
WORDPRESS = set(sitemap.WORDPRESS_SITEMAP_PATHS)


def discover(answers):
    asked = []

    def fetch(url, max_bytes=0, allowed_callback=None):
        asked.append(url)
        if allowed_callback is not None and not allowed_callback(url):
            return {'status_code': None, 'content': b'', 'content_type': '', 'final_url': url, 'error': 'refused', 'too_large': False}
        body = answers.get(url)
        return {'status_code': 200 if body is not None else 404, 'content': body or b'',
                'content_type': 'application/xml' if body is not None else 'text/html',
                'final_url': url, 'error': None, 'too_large': False}

    with mock.patch.object(sitemap, '_bounded_fetch_bytes', fetch), \
         mock.patch.object(sitemap, 'apply_robots_pacing', lambda *a, **k: None):
        result = sitemap.discover_and_expand_sitemaps('https://site.test/')
    return result, [u.removeprefix('https://site.test') for u in asked]


class WordPressGuessesLast(unittest.TestCase):
    def test_declared_sitemap_means_no_wordpress_request(self):
        result, asked = discover({'https://site.test/robots.txt': b'User-agent: *\nAllow: /\nSitemap: https://site.test/sitemap.xml\n',
                                  'https://site.test/sitemap.xml': URLSET})
        self.assertEqual(len(result.sitemaps_found), 1)
        self.assertFalse(WORDPRESS & set(asked), asked)

    def test_generic_path_found_means_no_wordpress_request(self):
        result, asked = discover({'https://site.test/robots.txt': b'User-agent: *\nAllow: /\n',
                                  'https://site.test/sitemap_index.xml': URLSET})
        self.assertEqual([r['url'] for r in result.sitemaps_found], ['https://site.test/sitemap_index.xml'])
        self.assertFalse(WORDPRESS & set(asked), asked)

    def test_wordpress_paths_are_asked_once_when_nothing_else_answers(self):
        result, asked = discover({'https://site.test/robots.txt': b'User-agent: *\nAllow: /\n',
                                  'https://site.test/wp-sitemap.xml': URLSET})
        self.assertEqual([r['url'] for r in result.sitemaps_found], ['https://site.test/wp-sitemap.xml'])
        self.assertLess(max(asked.index(p) for p in sitemap.COMMON_SITEMAP_PATHS), asked.index('/wp-sitemap.xml'))
        for path in sitemap.WORDPRESS_SITEMAP_PATHS:
            self.assertEqual(asked.count(path), 1, path)


if __name__ == '__main__':
    unittest.main(verbosity=2)
