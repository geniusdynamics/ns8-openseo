<!--
  Copyright (C) 2026 Genius Dynamics
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <cv-grid fullWidth>
    <cv-row>
      <cv-column class="page-title">
        <h2>{{ $t("settings.title") }}</h2>
      </cv-column>
    </cv-row>

    <cv-row v-if="error.getConfiguration">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.get-configuration')"
          :description="error.getConfiguration"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>

    <cv-row v-if="configured">
      <cv-column>
        <NsInlineNotification
          :kind="service_active ? 'success' : 'warning'"
          :title="$t('settings.configured_title')"
          :description="configuredDescription"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>

    <cv-row>
      <cv-column>
        <cv-tile :light="true">
          <cv-form @submit.prevent="configureModule">
            <NsTextInput
              :label="$t('settings.host')"
              placeholder="seo.example.org"
              v-model.trim="host"
              :helper-text="$t('settings.host_helper')"
              :invalid-message="error.host"
              :disabled="isFormDisabled"
              ref="host"
            />
            <NsToggle
              value="letsEncrypt"
              :label="core.$t('apps_lets_encrypt.request_https_certificate')"
              v-model="lets_encrypt"
              :disabled="isFormDisabled"
            >
              <template #tooltip>
                <div class="mg-bottom-sm">
                  {{ core.$t("apps_lets_encrypt.lets_encrypt_tips") }}
                </div>
              </template>
              <template slot="text-left">{{ $t("common.disabled") }}</template>
              <template slot="text-right">{{ $t("common.enabled") }}</template>
            </NsToggle>
            <NsToggle
              value="http2https"
              :label="$t('settings.http_to_https')"
              v-model="http2https"
              :disabled="isFormDisabled"
            >
              <template slot="text-left">{{ $t("common.disabled") }}</template>
              <template slot="text-right">{{ $t("common.enabled") }}</template>
            </NsToggle>

            <div class="radio-group-wrapper mg-bottom-lg">
              <label class="bx--label">{{ $t("settings.auth_mode") }}</label>
              <cv-radio-group :vertical="true">
                <cv-radio-button
                  v-model="auth_mode"
                  name="auth_mode"
                  value="password"
                  :label="$t('settings.auth_mode_password')"
                  :disabled="isFormDisabled"
                />
                <cv-radio-button
                  v-model="auth_mode"
                  name="auth_mode"
                  value="local_noauth"
                  :label="$t('settings.auth_mode_local_noauth')"
                  :disabled="isFormDisabled"
                />
              </cv-radio-group>
              <p v-if="error.auth_mode" class="invalid-text">
                {{ error.auth_mode }}
              </p>
              <NsInlineNotification
                v-if="auth_mode === 'local_noauth'"
                kind="warning"
                :title="$t('settings.local_noauth_title')"
                :description="$t('settings.local_noauth_description')"
                :showCloseButton="false"
              />
            </div>

            <NsInlineNotification
              kind="info"
              :title="$t('settings.providers_title')"
              :description="$t('settings.providers_description')"
              :showCloseButton="false"
              class="mg-bottom-lg"
            />

            <div
              v-for="group in configGroups"
              :key="group.title"
              class="config-group"
            >
              <h4 class="mg-bottom-sm">{{ $t(group.title) }}</h4>
              <p
                v-if="group.description"
                class="section-description mg-bottom-md"
              >
                {{ $t(group.description) }}
              </p>
              <template v-for="field in group.fields">
                <div
                  v-if="field.kind === 'secret'"
                  :key="field.key"
                  class="secret-field"
                >
                  <NsTextInput
                    :label="$t(field.label)"
                    type="password"
                    :placeholder="
                      savedSecrets[field.key]
                        ? $t('settings.saved_placeholder')
                        : field.placeholder || ''
                    "
                    :value="secrets[field.key]"
                    @input="setSecret(field.key, $event)"
                    :helper-text="$t(field.helper)"
                    :invalid-message="error[field.key]"
                    :disabled="isFormDisabled"
                  />
                  <NsCheckbox
                    v-if="savedSecrets[field.key]"
                    :label="$t('settings.clear_saved_value')"
                    v-model="clear_secrets"
                    :value="field.key"
                    :disabled="isFormDisabled"
                  />
                </div>
                <NsTextInput
                  v-else
                  :key="field.key"
                  :label="$t(field.label)"
                  :placeholder="field.placeholder || ''"
                  :value="values[field.key]"
                  @input="setValue(field.key, $event)"
                  :helper-text="field.helper ? $t(field.helper) : ''"
                  :invalid-message="error[field.key]"
                  :disabled="isFormDisabled"
                />
              </template>
            </div>

            <cv-row v-if="error.configureModule">
              <cv-column>
                <NsInlineNotification
                  kind="error"
                  :title="$t('action.configure-module')"
                  :description="error.configureModule"
                  :showCloseButton="false"
                />
              </cv-column>
            </cv-row>
            <cv-row v-if="validationErrorDetails.length">
              <cv-column>
                <NsInlineNotification
                  kind="error"
                  :title="$t('settings.validation_error_title')"
                  :showCloseButton="false"
                >
                  <template #description>
                    <div
                      v-for="(detail, index) in validationErrorDetails"
                      :key="index"
                    >
                      {{ detail }}
                    </div>
                  </template>
                </NsInlineNotification>
              </cv-column>
            </cv-row>

            <NsButton
              kind="primary"
              :icon="Save20"
              :loading="loading.configureModule"
              :disabled="isFormDisabled"
              >{{ $t("settings.save") }}</NsButton
            >
          </cv-form>
        </cv-tile>
      </cv-column>
    </cv-row>
  </cv-grid>
</template>

<script>
import to from "await-to-js";
import { mapState } from "vuex";
import {
  QueryParamService,
  UtilService,
  TaskService,
  IconService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";

// Every user-facing variable of the upstream compose files is listed here.
// Internal values (STORAGE_*/RUSTFS_*/AWS_*/CELLD_*/S3_ENDPOINT/PORT/RUST_LOG)
// are generated or fixed by the module, and BETTER_AUTH_SECRET/BETTER_AUTH_URL
// are generated by the init container from the hostname.
const CONFIG_GROUPS = [
  {
    title: "settings.group_seo_data",
    description: "settings.group_seo_data_description",
    fields: [
      {
        key: "dataforseo_api_key",
        kind: "secret",
        label: "settings.dataforseo_api_key",
        helper: "settings.dataforseo_api_key_helper",
      },
      {
        key: "treg_api_token",
        kind: "secret",
        label: "settings.treg_api_token",
        helper: "settings.treg_api_token_helper",
      },
      {
        key: "cloro_api_key",
        kind: "secret",
        label: "settings.cloro_api_key",
        helper: "settings.cloro_api_key_helper",
      },
      {
        key: "serp_provider",
        kind: "text",
        label: "settings.serp_provider",
        placeholder: "cloro",
        helper: "settings.serp_provider_helper",
      },
    ],
  },
  {
    title: "settings.group_ai",
    description: "settings.group_ai_description",
    fields: [
      {
        key: "openrouter_api_key",
        kind: "secret",
        label: "settings.openrouter_api_key",
        helper: "settings.openrouter_api_key_helper",
      },
      {
        key: "openrouter_base_url",
        kind: "text",
        label: "settings.openrouter_base_url",
        placeholder: "https://openrouter.ai/api/v1",
      },
      {
        key: "openrouter_model",
        kind: "text",
        label: "settings.openrouter_model",
      },
    ],
  },
  {
    title: "settings.group_google",
    description: "settings.group_google_description",
    fields: [
      {
        key: "google_client_id",
        kind: "text",
        label: "settings.google_client_id",
        helper: "settings.google_client_id_helper",
      },
      {
        key: "google_client_secret",
        kind: "secret",
        label: "settings.google_client_secret",
        helper: "settings.google_client_secret_helper",
      },
      {
        key: "google_maps_api_key",
        kind: "secret",
        label: "settings.google_maps_api_key",
        helper: "settings.google_maps_api_key_helper",
      },
    ],
  },
  {
    title: "settings.group_rendering",
    description: "settings.group_rendering_description",
    fields: [
      {
        key: "context_api_key",
        kind: "secret",
        label: "settings.context_api_key",
        helper: "settings.context_api_key_helper",
      },
      {
        key: "crawler_access_secret",
        kind: "secret",
        label: "settings.crawler_access_secret",
        helper: "settings.crawler_access_secret_helper",
      },
    ],
  },
];

const ALL_FIELDS = CONFIG_GROUPS.reduce(
  (all, group) => all.concat(group.fields),
  []
);
const SECRET_FIELDS = ALL_FIELDS.filter((field) => field.kind === "secret");
const TEXT_FIELDS = ALL_FIELDS.filter((field) => field.kind === "text");

function emptySecrets() {
  const secrets = {};
  for (const field of SECRET_FIELDS) {
    secrets[field.key] = "";
  }
  return secrets;
}

function emptyValues() {
  const values = {};
  for (const field of TEXT_FIELDS) {
    values[field.key] = "";
  }
  return values;
}

function emptySavedSecrets() {
  const saved = {};
  for (const field of SECRET_FIELDS) {
    saved[field.key] = false;
  }
  return saved;
}

function emptyErrors() {
  const errors = { host: "", auth_mode: "", configureModule: "" };
  for (const field of ALL_FIELDS) {
    errors[field.key] = "";
  }
  return errors;
}

export default {
  name: "Settings",
  mixins: [
    TaskService,
    IconService,
    UtilService,
    QueryParamService,
    PageTitleService,
  ],
  pageTitle() {
    return this.$t("settings.title") + " - " + this.appName;
  },
  data() {
    return {
      q: { page: "settings" },
      urlCheckInterval: null,
      host: "",
      lets_encrypt: false,
      http2https: true,
      auth_mode: "password",
      configGroups: CONFIG_GROUPS,
      secrets: emptySecrets(),
      values: emptyValues(),
      savedSecrets: emptySavedSecrets(),
      clear_secrets: [],
      configured: false,
      service_active: false,
      service_state: "",
      validationErrorDetails: [],
      loading: {
        getConfiguration: false,
        configureModule: false,
      },
      error: {
        getConfiguration: "",
        ...emptyErrors(),
      },
    };
  },
  computed: {
    ...mapState(["instanceName", "core", "appName"]),
    isFormDisabled() {
      return this.loading.getConfiguration || this.loading.configureModule;
    },
    configuredDescription() {
      if (!this.service_active) {
        return this.$t("settings.configured_inactive", {
          state: this.service_state || "unknown",
        });
      }
      return this.$t("settings.configured_active", { host: this.host });
    },
  },
  created() {
    this.getConfiguration();
  },
  beforeRouteEnter(to, from, next) {
    next((vm) => {
      vm.watchQueryData(vm);
      vm.urlCheckInterval = vm.initUrlBindingForApp(vm, vm.q.page);
    });
  },
  beforeRouteLeave(to, from, next) {
    clearInterval(this.urlCheckInterval);
    next();
  },
  methods: {
    setSecret(key, value) {
      this.secrets[key] = value;
    },
    setValue(key, value) {
      this.values[key] = value;
    },
    async getConfiguration() {
      this.loading.getConfiguration = true;
      this.error.getConfiguration = "";
      const taskAction = "get-configuration";
      const eventId = this.getUuid();
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.getConfigurationAborted
      );
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.getConfigurationCompleted
      );
      const res = await to(
        this.createModuleTaskForApp(this.instanceName, {
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      const err = res[0];
      if (err) {
        this.error.getConfiguration = this.getErrorMessage(err);
        this.loading.getConfiguration = false;
      }
    },
    getConfigurationAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.getConfiguration = this.$t("error.generic_error");
      this.loading.getConfiguration = false;
    },
    getConfigurationCompleted(taskContext, taskResult) {
      const config = taskResult.output || {};
      this.host = config.host || "";
      this.lets_encrypt = Boolean(config.lets_encrypt);
      this.http2https = config.http2https !== false;
      this.auth_mode = config.auth_mode || "password";
      const values = emptyValues();
      for (const field of TEXT_FIELDS) {
        values[field.key] = config[field.key] || "";
      }
      this.values = values;
      const saved = emptySavedSecrets();
      for (const field of SECRET_FIELDS) {
        saved[field.key] = Boolean(config["has_" + field.key]);
      }
      this.savedSecrets = saved;
      this.secrets = emptySecrets();
      this.clear_secrets = [];
      this.configured = Boolean(config.configured);
      this.service_active = Boolean(config.service_active);
      this.service_state = config.service_state || "";
      this.loading.getConfiguration = false;
      this.focusElement("host");
    },
    googleSecretAvailable() {
      const saved =
        this.savedSecrets.google_client_secret &&
        !this.clear_secrets.includes("google_client_secret");
      return Boolean(saved || (this.secrets.google_client_secret || "").trim());
    },
    validateConfigureModule() {
      this.clearErrors(this);
      this.validationErrorDetails = [];
      let ok = true;
      if (!this.host) {
        this.error.host = this.$t("common.required");
        this.focusElement("host");
        ok = false;
      }
      const crawler = (this.secrets.crawler_access_secret || "").trim();
      if (crawler && crawler.length < 32) {
        this.error.crawler_access_secret = this.$t(
          "settings.crawler_access_secret_too_short"
        );
        ok = false;
      }
      const hasGoogleSecret = this.googleSecretAvailable();
      if (this.values.google_client_id && !hasGoogleSecret) {
        this.error.google_client_secret = this.$t(
          "settings.google_client_secret_required"
        );
        ok = false;
      }
      if (hasGoogleSecret && !this.values.google_client_id) {
        this.error.google_client_id = this.$t(
          "settings.google_client_id_required"
        );
        ok = false;
      }
      return ok;
    },
    configureModuleData() {
      return {
        host: this.host.trim(),
        lets_encrypt: this.lets_encrypt,
        http2https: this.http2https,
        auth_mode: this.auth_mode,
        clear_secrets: this.clear_secrets,
        ...this.values,
        ...this.secrets,
      };
    },
    configureModuleValidationFailed(validationErrors) {
      this.loading.configureModule = false;
      for (const verr of validationErrors || []) {
        const param = verr.parameter || "configureModule";
        if (param in this.error) {
          this.error[param] = this.$t("settings." + verr.error);
          if (param === "host") {
            this.focusElement("host");
          }
        } else {
          this.error.configureModule = this.$t("settings." + verr.error);
        }
      }
    },
    async configureModule() {
      if (!this.validateConfigureModule()) {
        return;
      }
      this.loading.configureModule = true;
      this.error.configureModule = "";
      const taskAction = "configure-module";
      const eventId = this.getUuid();
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.configureModuleAborted
      );
      this.core.$root.$once(
        `${taskAction}-validation-failed-${eventId}`,
        this.configureModuleValidationFailed
      );
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.configureModuleCompleted
      );
      const res = await to(
        this.createModuleTaskForApp(this.instanceName, {
          action: taskAction,
          data: this.configureModuleData(),
          extra: {
            title: this.$t("settings.instance_configuration", {
              instance: this.instanceName,
            }),
            description: this.$t("settings.configuring"),
            eventId,
          },
        })
      );
      const err = res[0];
      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.configureModule = this.getErrorMessage(err);
        this.loading.configureModule = false;
      }
    },
    configureModuleAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.configureModule = this.$t("error.generic_error");
      this.loading.configureModule = false;
    },
    configureModuleCompleted() {
      this.loading.configureModule = false;
      this.getConfiguration();
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.mg-bottom-sm {
  margin-bottom: $spacing-03;
}
.mg-bottom-md {
  margin-bottom: $spacing-05;
}
.mg-bottom-lg {
  margin-bottom: $spacing-07;
}
.radio-group-wrapper {
  margin-top: $spacing-05;
}
.config-group {
  margin-bottom: $spacing-08;
}
.secret-field {
  margin-bottom: $spacing-05;
}
.section-description {
  max-width: 42rem;
  color: $text-02;
}
.invalid-text {
  color: #da1e28;
  font-size: 0.75rem;
  margin-top: 0.25rem;
}
</style>
