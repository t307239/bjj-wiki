// Run with node scripts/test_second_look_02.cjs. No network or external packages.
'use strict';
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const read = file => readFileSync(join(__dirname, '..', file), 'utf8');
const script = read('assets/second-look/crab-ride.js');
const origin = 'https://wiki.bjj-app.net';
const page = origin + '/en/second-look/crab-ride.html';
const campaign = '?utm_source=bluesky&utm_medium=social&utm_campaign=second_look_02';

// Use the actual article's links and timestamps. Only simulate the DOM the player uses.
function load({ lang = 'en', url = page, navigator = {}, referrer = '' } = {}) {
  const html = read(lang + '/second-look/crab-ride.html');
  assert.ok(html.includes('<html lang="' + lang + '">'));
  assert.match(html, /src="\/assets\/second-look\/crab-ride\.js"/);
  assert.doesNotMatch(html, /<iframe|googletagmanager\.com/);
  const state = { tags: [], window: { innerHeight: 800 } };
  const buttons = html.includes('id="usage"') ? { usage: { hidden: true }, allow: {}, decline: {} } : {};
  const element = tag => ({
    tag, children: [], hidden: true,
    append(...items) { this.children.push(...items); },
    replaceChildren() { this.children = []; },
    focus() { state.focus = this; },
    scrollIntoView() {},
  });
  const cases = [...html.matchAll(/<section class="case" data-name="([^"]+)" data-video="([^"]+)">([\s\S]*?)<\/section>/g)]
    .map(([, name, video, body]) => {
      const stage = element('div');
      const links = [...body.matchAll(/<a class="watch" href="([^"]+)" data-end="(\d+)"[^>]*>([^<]+)<\/a>/g)]
        .map(([, href, end, textContent]) => ({
          ...element('a'), href: href.replace('&amp;', '&'), dataset: { end }, textContent,
          addEventListener(type, callback) { assert.equal(type, 'click'); this.handler = callback; },
          click(modifiers = {}) {
            let prevented = false;
            this.handler?.({ button: 0, ...modifiers, preventDefault() { prevented = true; } });
            return prevented;
          },
        }));
      const nodes = { '.stage': stage, '.watch': links[0], h2: { textContent: name } };
      return {
        ...element('section'), links, stage, dataset: { name, video },
        querySelector: key => nodes[key],
        querySelectorAll: key => key === '.watch' ? links : [],
      };
    });
  const document = {
    documentElement: { lang }, referrer, getElementById: id => buttons[id],
    querySelectorAll: key => key === '.case' ? cases : [], createElement: element,
    head: { appendChild: tag => state.tags.push(tag) },
  };
  vm.runInNewContext(script, { document, navigator, window: state.window, location: new URL(url), URL, URLSearchParams });
  const [pj, espen] = cases;
  const queue = () => (state.window.dataLayer || []).map(args => Array.from(args));
  const events = () => Array.from(queue().filter(args => args[0] === 'event'), args => args[1]);
  return { state, buttons, pj, espen, queue, events };
}

test('players work without measurement on Japanese, preview, QA and privacy opt-outs', () => {
  for (const options of [
    { lang: 'ja', url: page.replace('/en/', '/ja/') },
    { url: page.replace(origin, 'https://preview.example') }, { url: page + '?qa=1' },
    { navigator: { doNotTrack: '1' } }, { navigator: { globalPrivacyControl: true } },
  ]) {
    const { state, buttons, pj } = load(options);
    assert.notEqual(buttons.usage?.hidden, false);
    assert.equal(buttons.allow?.onclick, undefined);
    assert.equal(pj.links[0].click(), true);
    assert.equal(pj.stage.hidden, false);
    assert.equal(state.window.dataLayer, undefined);
    assert.equal(state.tags.length, 0);
  }
});

test('declining leaves analytics off and modified clicks keep the original links', () => {
  const { buttons, pj, espen, state } = load();
  assert.equal(buttons.usage.hidden, false);
  buttons.decline.onclick();
  assert.equal(buttons.usage.hidden, true);
  assert.equal(pj.links[0].click({ metaKey: true }), false);
  assert.equal(pj.stage.children.length, 0);
  espen.links[0].click();
  assert.equal(state.window.dataLayer, undefined);
  assert.equal(state.tags.length, 0);
  assert.equal(load({ url: 'file:///crab-ride.html' }).pj.links[0].click(), false);
});

test('PJ twice then compare to Espen records two milestones and only one current frame', () => {
  const { state, buttons, pj, espen, events } = load();
  buttons.allow.onclick();
  pj.links[0].click();
  const firstFrame = pj.stage.children[0];
  assert.match(firstFrame.src, /start=115&end=145/);
  pj.links[1].click();
  assert.equal(pj.stage.children.length, 2);
  const [frame, bar] = pj.stage.children;
  assert.notEqual(frame, firstFrame);
  assert.equal(state.focus, frame);
  assert.match(frame.src, /^https:\/\/www\.youtube-nocookie\.com\/embed\/-0xdWKfbbYE\?.*start=205&end=228/);
  const [compare, fallback] = bar.children;
  assert.equal(fallback.href, 'https://www.youtube.com/watch?v=-0xdWKfbbYE&t=205s');
  assert.equal(fallback.target, '_blank');
  assert.match(fallback.rel, /noopener/);
  assert.deepEqual(events(), ['sl02_first_open']);
  compare.onclick();
  assert.equal(pj.stage.children.length, 0);
  assert.equal(pj.stage.hidden, true);
  assert.equal(espen.stage.hidden, false);
  const [other, controls] = espen.stage.children;
  assert.match(other.src, /\/embed\/yBPqsi4NfGQ\?.*start=197&end=234/);
  assert.equal(controls.children[1].href, espen.links[0].href);
  controls.children[2].onclick();
  assert.equal(state.focus, espen.links[0]);
  assert.equal(espen.stage.hidden, true);
  assert.equal(espen.stage.children.length, 0);
  pj.links[0].click();
  espen.links[0].click();
  assert.deepEqual(events(), ['sl02_first_open', 'sl02_both_open']);
});

test('Espen then PJ by direct links ignores all opens before consent', () => {
  const { state, buttons, pj, espen, events } = load();
  pj.links[0].click();
  assert.equal(state.window.dataLayer, undefined);
  assert.equal(state.tags.length, 0);
  buttons.allow.onclick();
  assert.deepEqual(events(), []);
  espen.links[0].click();
  assert.deepEqual(events(), ['sl02_first_open']);
  pj.links[1].click();
  assert.deepEqual(events(), ['sl02_first_open', 'sl02_both_open']);
});

test('opt-in loads once and forwards only known campaign fields and referrer origin', () => {
  for (const [query, expected] of [
    [campaign + '&extra=private#private', page + campaign],
    [campaign.replace('bluesky', 'private'), page],
    [campaign.replace('social', 'private'), page],
    [campaign.replace('_02', '_01'), page],
  ]) {
    const { state, buttons, queue } = load({ url: page + query, referrer: 'https://ref.example/private?q=private' });
    buttons.allow.onclick();
    buttons.allow.onclick();
    assert.equal(state.tags.length, 1);
    const [consent, , config] = queue();
    assert.equal(consent[2].analytics_storage, 'granted');
    for (const key of ['ad_storage', 'ad_user_data', 'ad_personalization']) assert.equal(consent[2][key], 'denied');
    assert.equal(config[2].page_location, expected);
    assert.equal(config[2].page_referrer, 'https://ref.example/');
    assert.equal(config[2].allow_google_signals, false);
    assert.equal(config[2].allow_ad_personalization_signals, false);
    assert.doesNotMatch(JSON.stringify(queue()), /private/);
  }
});

test('Japanese Second Look issues follow the Wiki spelling for berimbolo', () => {
  const { readdirSync } = require('node:fs');
  const entry = read('data/glossary.csv').split(/\r?\n/).find(line => line.startsWith('berimbolo,'));
  assert.ok(entry, 'Missing berimbolo in data/glossary.csv');
  const [, en, ja] = entry.split(',');
  assert.equal(en, 'Berimbolo');
  assert.equal(ja, 'ベリンボロ');
  const directory = 'ja/second-look';
  for (const name of readdirSync(join(__dirname, '..', directory)).filter(n => n.endsWith('.html'))) {
    const page = read(directory + '/' + name).normalize('NFKC');
    assert.doesNotMatch(page, /ベルンボロ|ベルリンボロ/, name + ' should use ' + ja);
    if (name === 'berimbolo.html' || name === 'crab-ride.html') assert.ok(page.includes(ja), name);
  }
});
