*** Settings ***
Library    SSHLibrary
Library    Collections

*** Variables ***
# Reserved .test TLD: nothing resolves it, Traefik serves the route locally.
${HOST}    openseo.ns8-ci.test

*** Keywords ***
Run action
    [Arguments]    ${action}    ${data}={}
    ${output}  ${rc} =    Execute Command    api-cli run module/${module_id}/${action} --data '${data}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${action} failed: ${output}
    ${result} =    Evaluate    json.loads($output)    modules=json
    RETURN    ${result}

Action fails
    [Arguments]    ${action}    ${data}
    ${output}  ${rc} =    Execute Command    api-cli run module/${module_id}/${action} --data '${data}'
    ...    return_rc=True
    Should Not Be Equal As Integers    ${rc}  0    ${action} unexpectedly succeeded: ${output}
    RETURN    ${output}

Module state
    [Arguments]    ${command}
    ${output}  ${rc} =    Execute Command    runagent -m ${module_id} ${command}
    ...    return_rc=True
    RETURN    ${output}    ${rc}

App health answers
    # The pod publishes nginx on 127.0.0.1:TCP_PORT.
    ${port}  ${rc} =    Module state    printenv TCP_PORT
    Should Be Equal As Integers    ${rc}  0
    ${body}  ${rc} =    Execute Command    curl -fsS --max-time 10 http://127.0.0.1:${port}/api/health
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${body}

App answers through Traefik
    ${code} =    Execute Command    curl -ks -o /dev/null -w '\%{http_code}' --max-time 20 --resolve ${HOST}:443:127.0.0.1 https://${HOST}/api/health
    Should Be Equal    ${code}    200

*** Test Cases ***
Check if openseo is installed correctly
    ${output}  ${rc} =    Execute Command    add-module ${IMAGE_URL} 1
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    &{output} =    Evaluate    ${output}
    Set Suite Variable    ${module_id}    ${output.module_id}

    ${config} =    Run action    get-configuration
    Should Be Equal    ${config}[host]    ${EMPTY}
    Should Not Be True    ${config}[configured]
    Should Be Equal    ${config}[auth_mode]    password
    Should Not Be True    ${config}[has_dataforseo_api_key]
    Should Not Be True    ${config}[has_google_client_secret]

Check if invalid settings are refused
    ${output} =    Action fails    configure-module    {"host":""}
    Should Contain    ${output}    host
    ${output} =    Action fails    configure-module    {"host":"nodot"}
    Should Contain    ${output}    host
    ${output} =    Action fails    configure-module    {"host":"${HOST}","auth_mode":"invalid"}
    Should Contain    ${output}    auth_mode

Check if openseo can be configured and answers
    ${rc} =    Execute Command    api-cli run module/${module_id}/configure-module --data '{"host":"${HOST}","http2https":true,"lets_encrypt":false,"auth_mode":"local_noauth"}'
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0

    # The init container runs migrations on the first start: allow several minutes.
    Wait Until Keyword Succeeds    20 min    10 sec    App health answers

    ${config} =    Run action    get-configuration
    Should Be Equal    ${config}[host]    ${HOST}
    Should Be Equal    ${config}[auth_mode]    local_noauth
    Should Be Equal    ${config}[better_auth_url]    https://${HOST}
    Should Be True    ${config}[configured]
    Should Be True    ${config}[service_active]

    App answers through Traefik

Check if secrets are isolated
    ${mode}  ${rc} =    Module state    stat -c %a passwords.env
    Should Be Equal As Integers    ${rc}  0
    Should Be Equal    ${mode}    600
    ${mode}  ${rc} =    Module state    stat -c %a storage.env
    Should Be Equal As Integers    ${rc}  0
    Should Be Equal    ${mode}    600
    ${secret}  ${rc} =    Module state    sed -n 's/^STORAGE_SECRET_KEY=//p' passwords.env
    Should Be Equal As Integers    ${rc}  0
    Should Not Be Equal    ${secret}    ${EMPTY}
    ${rc} =    Execute Command    runagent -m ${module_id} grep -q "${secret}" environment
    ...    return_rc=True  return_stdout=False
    Should Not Be Equal As Integers    ${rc}  0    storage secret leaked into state/environment
    ${output}  ${rc} =    Execute Command    runagent -m ${module_id} python3 -c 'import agent,os; r=agent.redis_connect(use_replica=True); env=r.hgetall("module/"+os.environ["MODULE_ID"]+"/environment"); print(any("${secret}" in str(v) for v in env.values()))'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0    ${output}
    Should Be Equal    ${output}    False

Check if the NethServer backup saves the instance
    ${output}  ${rc} =    Execute Command    api-cli run cluster/list-cluster-backup-endpoints
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0
    ${url} =    Evaluate    json.loads($output)["endpoints"][0]["url"]    modules=json
    ${output}  ${rc} =    Execute Command    api-cli run cluster/add-backup-repository --data '{"name":"openseo-test","provider":"cluster","url":"${url}","password":"","parameters":{}}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0
    ${repository} =    Evaluate    json.loads($output)["id"]    modules=json
    Set Suite Variable    ${repository}
    ${output}  ${rc} =    Execute Command    api-cli run cluster/add-backup --data '{"name":"openseo-test","repository":"${repository}","schedule":"daily","retention":1,"instances":["${module_id}"],"enabled":true}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0
    ${backup_id} =    Evaluate    int($output)
    # module-backup runs module-dump-state, Restic, then module-cleanup-state
    ${rc} =    Execute Command    api-cli run cluster/run-backup --data '{"id":${backup_id}}'
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
    ${uuid}  ${rc} =    Execute Command    runagent -m ${module_id} printenv MODULE_UUID
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0
    Set Suite Variable    ${backup_path}    openseo/${uuid.strip()}

Check if the instance restores from the backup
    ${output}  ${rc} =    Execute Command    api-cli run cluster/restore-module --data '{"repository":"${repository}","path":"${backup_path}","snapshot":"","node":1,"replace":true}'
    ...    return_rc=True
    Should Be Equal As Integers    ${rc}  0
    ${result} =    Evaluate    json.loads($output)    modules=json
    Should Not Be Equal    ${result}[module_id]    ${module_id}
    Set Suite Variable    ${module_id}    ${result}[module_id]

Check if the restored instance keeps its configuration
    ${config} =    Run action    get-configuration
    Should Be Equal    ${config}[host]    ${HOST}
    Should Be Equal    ${config}[auth_mode]    local_noauth
    Should Be True    ${config}[configured]

Check if the restored instance keeps its data and answers
    Wait Until Keyword Succeeds    20 min    10 sec    App health answers

Check if openseo is removed correctly
    ${rc} =    Execute Command    remove-module --no-preserve ${module_id}
    ...    return_rc=True  return_stdout=False
    Should Be Equal As Integers    ${rc}  0
