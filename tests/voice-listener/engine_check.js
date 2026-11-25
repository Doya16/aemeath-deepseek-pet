'use strict';
// Matching checks for listen.js's engine with the pet's default table (written by the Python test).
// usage: node engine_check.js <listener-config.json>   exit 1 on any failure
const {readFileSync} = require('node:fs');
const engine = require('../../resources/voice-listener/engine.js');
const config = JSON.parse(readFileSync(process.argv[2], 'utf8'));
let failures = 0;
const check = (name, ok, detail = '') => { if (!ok) { failures++; console.log(`FAIL ${name} :: ${detail}`); } };
const say = text => { const v = engine.interpret(text, config); return v.matched === 'command' ? v.state : null; };

for (const command of config.commands) {
  for (const phrase of command.phrases) check(`"${phrase}"`, say(`爱弥斯，${phrase}`) === command.state, say(`爱弥斯，${phrase}`));
}
for (const text of ['今天天气不错', '爱弥斯，随便说点什么', '爱弥斯', '那个功能怎么用', '帮我看下这段代码',
  '叫爱你妈说她是最美的，你同意不同意？', '他说小矮人同意了', '摸摸头']) check(`negative "${text}"`, say(text) === null, say(text));
for (const [text, expected] of [['小爱，摸摸头', 'pet'], ['小艾，哈气', 'doubleclick'], ['晓爱，晚安', 'unknown'],
  ['小爱，随便聊两句', null], ['爱弥斯，休息一下', 'feed']]) check(`address "${text}"`, say(text) === expected, say(text));
for (const [text, expected] of [['爱弥斯，哈汽', 'doubleclick'], ['爱弥斯，哈奇', 'doubleclick'], ['爱弥斯，贴铁', 'drop'],
  ['爱弥斯，帖帖', 'drop'], ['爱弥斯，对马', 'paused'], ['爱弥斯，遥头', 'paused'], ['爱弥斯，吃薯条', 'thinking'],
  ['爱弥斯，冻手', 'working'], ['爱弥斯，打她', 'working'], ['爱弥斯，麦萌', 'waiting'], ['爱弥斯，点投', 'done'],
  ['爱弥斯，到欠', 'error'], ['爱弥斯，奈茶', 'feed'], ['爱弥斯，磨磨', 'pet'], ['爱弥斯，报报', 'pet'],
  ['爱弥斯，牌牌', 'pet'], ['爱弥斯，晚按', 'unknown'], ['艾迷斯，摸摸头', 'pet']]) check(`homophone "${text}"`, say(text) === expected, say(text));
const noName = {...config, requireWakeWord: false};
check('without the name', engine.interpret('摸摸头', noName).state === 'pet');
console.log(failures ? `${failures} check(s) failed` : 'all engine checks passed');
process.exit(failures ? 1 : 0);
