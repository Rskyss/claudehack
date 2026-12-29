'use strict';
const server = { scheme: 'http', host: '127.0.0.1', port: 8121 };
const value = { mode: 'fixed_servers', rules: { singleProxy: server } };
function show(ok) {
  chrome.action.setBadgeBackgroundColor({color: ok ? '#156A50' : '#AD2C23'});
  chrome.action.setBadgeText({text: ok ? 'ON' : '!'});
  chrome.action.setTitle({title: ok
    ? '代理已设置为 127.0.0.1:8121。此标记仅表示设置生效，不代表出口核验。'
    : '代理设置未生效，请暂停使用此窗口。'});
}
function verify() {
  chrome.proxy.settings.get({incognito: false}, (state) => {
    if (chrome.runtime.lastError) return show(false);
    const proxy = state?.value?.rules?.singleProxy;
    show(state?.levelOfControl === 'controlled_by_this_extension' &&
      state.value.mode === 'fixed_servers' && proxy?.scheme === server.scheme &&
      proxy.host === server.host && proxy.port === server.port);
  });
}
function setup() {
  chrome.proxy.settings.set({value, scope:'regular'}, () => {
    if (chrome.runtime.lastError) return show(false);
    verify();
  });
}
chrome.runtime.onInstalled.addListener(setup);
chrome.runtime.onStartup.addListener(verify);
chrome.proxy.settings.onChange.addListener(verify);
chrome.action.onClicked.addListener(verify);
