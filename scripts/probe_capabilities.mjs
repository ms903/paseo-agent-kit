#!/usr/bin/env node
import { existsSync, readFileSync, realpathSync } from 'node:fs';
import { delimiter, dirname, join, resolve } from 'node:path';
import { homedir } from 'node:os';
import { pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
import { parseArgs } from 'node:util';
import { randomUUID } from 'node:crypto';

function cliRoot() {
  const candidates = [];
  if (process.env.PASEO_CLI_DIR) candidates.push(resolve(process.env.PASEO_CLI_DIR));
  else {
    for (const part of (process.env.PATH ?? '').split(delimiter)) {
      const executable = join(part, 'paseo');
      if (!existsSync(executable)) continue;
      let directory = dirname(realpathSync(executable));
      while (directory !== dirname(directory)) {
        candidates.push(directory);
        directory = dirname(directory);
      }
    }
    candidates.push('/usr/local/lib/node_modules/@getpaseo/cli',
      '/usr/lib/node_modules/@getpaseo/cli',
      join(dirname(dirname(process.execPath)), 'lib/node_modules/@getpaseo/cli'),
      join(homedir(), '.npm-global/lib/node_modules/@getpaseo/cli'));
  }
  for (const directory of candidates) {
    const file = join(directory, 'package.json');
    if (existsSync(file) && JSON.parse(readFileSync(file, 'utf8')).name === '@getpaseo/cli') {
      return directory;
    }
  }
  throw new Error('CLI_NOT_FOUND');
}

const asModule = file => import(pathToFileURL(file).href);
const selectModes = modes => (modes ?? []).map(mode => ({ id: mode.id, label: mode.label }));
const selectModels = models => (models ?? []).map(model => ({
  id: model.id, label: model.label,
  thinkingOptions: (model.thinkingOptions ?? []).map(option => ({ id: option.id, label: option.label })),
  defaultThinkingOptionId: model.defaultThinkingOptionId,
}));

const selectCliModels = models => (models ?? []).map(model => ({
  id: model.id, model: model.label,
  thinkingOptionIds: (model.thinkingOptions ?? []).map(option => option.id),
  defaultThinkingOptionId: model.defaultThinkingOptionId ?? null,
  thinkingOptions: (model.thinkingOptions ?? []).map(option => option.id).join(', ') || 'none',
}));

async function main() {
  let version = null;
  let client;
  const { values } = parseArgs({ options: {
    home: { type: 'string' }, cwd: { type: 'string' }, providers: { type: 'string' },
    timeout: { type: 'string', default: '15000' },
    'validate-config': { type: 'string' }, 'read-only': { type: 'boolean' },
  } });
  const validating = values['validate-config'] !== undefined;
  try {
    const root = cliRoot();
    version = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8')).version;
    const require = createRequire(join(root, 'package.json'));
    if (validating) {
      const serverDirectory = dirname(require.resolve('@getpaseo/server/daemon-control'));
      const { PersistedConfigSchema } = await asModule(join(serverDirectory, 'persisted-config.js'));
      let data;
      try { data = JSON.parse(readFileSync(values['validate-config'], 'utf8')); }
      catch { return { ok: false, paseoVersion: version, errors: [{ code: 'INVALID_JSON_OR_UNREADABLE' }] }; }
      const result = PersistedConfigSchema.safeParse(data);
      // Zod messages and union details may include input values. Emit codes and safe paths only.
      const known = new Set(['daemon', 'agents', 'providers', 'agentProfiles', 'autoArchiveAfterMerge',
        'mcp', 'injectIntoAgents', 'extends', 'command', 'enabled', 'paseoTools', 'version', 'tools', 'groups', 'orchestration', 'schedules',
        'changeRequests', 'browser', 'featureValues', 'systemPrompt']);
      return { ok: result.success, paseoVersion: version, errors: result.success ? [] :
        result.error.issues.map(issue => ({ code: issue.code,
          path: issue.path.map(part => typeof part === 'number' || known.has(part) ? part : '<field>') })) };
    }
    const timeout = Number(values.timeout);
    if (!Number.isFinite(timeout) || timeout <= 0) throw new Error('INVALID_TIMEOUT');
    const home = resolve(values.home ?? process.env.PASEO_HOME ?? join(homedir(), '.paseo'));
    const cwd = resolve(values.cwd ?? process.cwd());
    let daemonModule, clientModule;
    try {
      daemonModule = require.resolve('@getpaseo/server/daemon-control');
      clientModule = require.resolve('@getpaseo/client/node');
    } catch {
      if (values['read-only'] || !existsSync(join(root, 'dist/utils/client.js'))) throw new Error('CLIENT_UNAVAILABLE');
    }
    if (daemonModule && clientModule) {
      const { waitForDaemonReady, readLocalCredentialForTarget } = await import(daemonModule);
      const { createHostClient, parseHostTarget } = await import(clientModule);
      const { listen } = await waitForDaemonReady(home, { timeoutMs: timeout });
      const targetPassword = parseHostTarget(listen).password;
      const token = !targetPassword ? readLocalCredentialForTarget(home, listen) : null;
      const password = targetPassword || (!token ? (process.env.PASEO_PASSWORD || undefined) : undefined);
      client = createHostClient(listen, { clientId: `kit_${randomUUID()}`, clientType: 'cli',
        appVersion: version, connectTimeoutMs: timeout, reconnect: { enabled: false },
        ...(password ? { password } : {}),
        ...(token ? { localCredential: () => readLocalCredentialForTarget(home, listen) ?? undefined } : {}),
      });
      await client.connect();
    } else {
      const helpers = await asModule(join(root, 'dist/utils/client.js'));
      client = await helpers.connectToDaemon({ target: { kind: 'instance', home }, timeout });
    }
    // Bound RPCs as well as the initial connection.
    async function bounded(operation) {
      let timer;
      try { return await Promise.race([operation,
        new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('RPC_TIMEOUT')), timeout); }),
      ]); } finally { clearTimeout(timer); }
    }
    const snapshot = await bounded(client.getProvidersSnapshot({ cwd }));
    const requested = values.providers?.split(',').filter(Boolean);
    const entries = requested ? requested.map(provider => snapshot.entries.find(entry => entry.provider === provider)
      ?? { provider, enabled: false, status: 'unavailable' }) : snapshot.entries;
    const providers = [];
    const cliModels = {};
    for (const entry of entries) {
      const item = { provider: entry.provider, enabled: entry.enabled, status: entry.status,
        modes: selectModes(entry.modes), models: [] };
      try {
        const models = await bounded(client.listProviderModels(entry.provider, { cwd }));
        const modes = await bounded(client.listProviderModes(entry.provider, { cwd }));
        item.models = selectModels(models.models);
        item.modes = selectModes(modes.modes);
        if (models.error || modes.error) item.error = 'PROVIDER_QUERY_FAILED';
      } catch { item.error = 'PROVIDER_QUERY_FAILED'; }
      try {
        const unscoped = await bounded(client.listProviderModels(entry.provider));
        cliModels[entry.provider] = unscoped.error ? [] : selectCliModels(unscoped.models);
      } catch { cliModels[entry.provider] = []; }
      providers.push(item);
    }
    const finalSnapshot = await bounded(client.getProvidersSnapshot({ cwd }));
    for (const item of providers) {
      const entry = finalSnapshot.entries.find(entry => entry.provider === item.provider);
      item.enabled = entry?.enabled ?? false;
      item.status = entry?.status ?? 'unavailable';
    }
    return { daemonReachable: true, paseoVersion: version,
      daemonVersion: client.getLastServerInfoMessage()?.version ?? null, cwd, providers, cliModels };
  } catch {
    return validating ? { ok: false, paseoVersion: version, errors: [{ code: 'SCHEMA_UNAVAILABLE' }] }
      : { daemonReachable: false, paseoVersion: version, providers: [], error: 'DAEMON_OR_PROBE_UNAVAILABLE' };
  } finally {
    if (client) await client.close();
  }
}

try {
  const result = await main();
  console.log(JSON.stringify(result));
  if (result.ok === false) process.exitCode = 1;
} catch {
  console.log(JSON.stringify({ ok: false, errors: [{ code: 'PROBE_FAILED' }] }));
  process.exitCode = 1;
}
