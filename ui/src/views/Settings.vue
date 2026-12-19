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

            <div class="radio-group-wrapper mg-bottom-md">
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

            <h4 class="mg-bottom-sm">
              {{ $t("settings.credentials_section") }}
            </h4>
            <p class="mg-bottom-md section-description">
              {{ $t("settings.credentials_section_description") }}
            </p>

            <div
              v-for="field in secretFields"
              :key="field.key"
              class="secret-field"
            >
              <NsTextInput
                :label="$t(field.label)"
                type="password"
                :placeholder="
                  savedSecrets[field.key]
                    ? $t('settings.saved_placeholder')
                    : field.placeholder
                "
                v-model.trim="secrets[field.key]"
                :helper-text="$t(field.helper)"
                :invalid-message="error[field.key]"
                :disabled="isFormDisabled"
                :ref="field.key"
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
              :label="$t('settings.google_client_id')"
              v-model.trim="google_client_id"
              :helper-text="$t('settings.google_client_id_helper')"
              :invalid-message="error.google_client_id"
              :disabled="isFormDisabled"
              ref="google_client_id"
            />
            <NsTextInput
              :label="$t('settings.openrouter_base_url')"
              placeholder="https://openrouter.ai/api/v1"
              v-model.trim="openrouter_base_url"
              :invalid-message="error.openrouter_base_url"
              :disabled="isFormDisabled"
              ref="openrouter_base_url"
            />
            <NsTextInput
              :label="$t('settings.openrouter_model')"
              v-model.trim="openrouter_model"
              :invalid-message="error.openrouter_model"
              :disabled="isFormDisabled"
              ref="openrouter_model"
            />
            <NsTextInput
              :label="$t('settings.serp_provider')"
              placeholder="cloro"
              v-model.trim="serp_provider"
              :helper-text="$t('settings.serp_provider_helper')"
              :invalid-message="error.serp_provider"
              :disabled="isFormDisabled"
              ref="serp_provider"
            />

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

const SECRET_FIELDS = [
  {
    key: "dataforseo_api_key",
    label: "settings.dataforseo_api_key",
    helper: "settings.dataforseo_api_key_helper",
    placeholder: "",
  },
  {
    key: "treg_api_token",
    label: "settings.treg_api_token",
    helper: "settings.treg_api_token_helper",
    placeholder: "",
  },
  {
    key: "openrouter_api_key",
    label: "settings.openrouter_api_key",
    helper: "settings.openrouter_api_key_helper",
    placeholder: "",
  },
  {
    key: "google_client_secret",
    label: "settings.google_client_secret",
    helper: "settings.google_client_secret_helper",
    placeholder: "",
  },
  {
    key: "context_api_key",
    label: "settings.context_api_key",
    helper: "settings.context_api_key_helper",
    placeholder: "",
  },
  {
    key: "google_maps_api_key",
    label: "settings.google_maps_api_key",
    helper: "settings.google_maps_api_key_helper",
    placeholder: "",
  },
  {
    key: "crawler_access_secret",
    label: "settings.crawler_access_secret",
    helper: "settings.crawler_access_secret_helper",
    placeholder: "",
  },
  {
    key: "cloro_api_key",
    label: "settings.cloro_api_key",
    helper: "settings.cloro_api_key_helper",
    placeholder: "",
  },
];

function emptySecrets() {
  const secrets = {};
  for (const field of SECRET_FIELDS) {
    secrets[field.key] = "";
  }
  return secrets;
}

function emptySavedSecrets() {
  const saved = {};
  for (const field of SECRET_FIELDS) {
    saved[field.key] = false;
  }
  return saved;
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
      google_client_id: "",
      openrouter_base_url: "",
      openrouter_model: "",
      serp_provider: "",
      secretFields: SECRET_FIELDS,
      secrets: emptySecrets(),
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
        configureModule: "",
        host: "",
        auth_mode: "",
        google_client_id: "",
        google_client_secret: "",
        openrouter_base_url: "",
        openrouter_model: "",
        serp_provider: "",
        dataforseo_api_key: "",
        treg_api_token: "",
        openrouter_api_key: "",
        context_api_key: "",
        google_maps_api_key: "",
        crawler_access_secret: "",
        cloro_api_key: "",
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
      this.google_client_id = config.google_client_id || "";
      this.openrouter_base_url = config.openrouter_base_url || "";
      this.openrouter_model = config.openrouter_model || "";
      this.serp_provider = config.serp_provider || "";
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
    validateConfigureModule() {
      this.clearErrors(this);
      this.validationErrorDetails = [];
      let ok = true;
      if (!this.host) {
        this.error.host = this.$t("common.required");
        this.focusElement("host");
        ok = false;
      }
      if (this.auth_mode === "local_noauth" && !this.http2https) {
        // Not fatal: the app still runs, but warn through the helper text.
      }
      const crawler = (this.secrets.crawler_access_secret || "").trim();
      if (crawler && crawler.length < 32) {
        this.error.crawler_access_secret = this.$t(
          "settings.crawler_access_secret_too_short"
        );
        ok = false;
      }
      const hasGoogleSecret =
        this.savedSecrets.google_client_secret ||
        Boolean((this.secrets.google_client_secret || "").trim());
      if (this.google_client_id && !hasGoogleSecret) {
        this.error.google_client_secret = this.$t(
          "settings.google_client_secret_required"
        );
        ok = false;
      }
      if (hasGoogleSecret && !this.google_client_id) {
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
        google_client_id: this.google_client_id.trim(),
        openrouter_base_url: this.openrouter_base_url.trim(),
        openrouter_model: this.openrouter_model.trim(),
        serp_provider: this.serp_provider.trim(),
        clear_secrets: this.clear_secrets,
        ...this.secrets,
      };
    },
    configureModuleValidationFailed(validationErrors) {
      this.loading.configureModule = false;
      let focused = false;
      for (const verr of validationErrors || []) {
        const param = verr.parameter || "configureModule";
        if (param in this.error) {
          this.error[param] = this.$t("settings." + verr.error);
          if (!focused) {
            const ref = this.$refs[param];
            if (ref) {
              this.focusElement(param);
              focused = true;
            }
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
