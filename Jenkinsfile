// Needs: Generic Webhook Trigger plugin, jq, openssl,
// and two "Secret text" credentials: webhook-token and api-secret
pipeline {
  agent any
  triggers {
    GenericTrigger(
      genericVariables: [
        [key: 'ACTION', value: '$.action'],
        [key: 'REPO',   value: '$.repository.full_name'],
        [key: 'PR',     value: '$.number'],
        [key: 'SHA',    value: '$.pull_request.head.sha'],
        [key: 'BRANCH', value: '$.pull_request.head.ref']
      ],
      tokenCredentialId: 'webhook-token',
      regexpFilterText: '$ACTION',
      regexpFilterExpression: '^(opened|synchronize|reopened)$'
    )
  }
  stages {
    stage('Request review') {
      when { expression { return env.PR?.trim() } }  // skips the first manual run
      steps {
        withCredentials([string(credentialsId: 'api-secret', variable: 'SECRET')]) {
          // single quotes: branch names are never expanded by Groovy
          sh '''
            set +x
            BODY=$(jq -nc --arg r "$REPO" --argjson p "$PR" --arg s "$SHA" --arg b "$BRANCH" \
              '{repo:$r, pr_number:$p, commit_sha:$s, branch:$b}')
            SIG=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$SECRET" | awk '{print $NF}')
            curl -fsS -X POST "${API_URL:-http://localhost:8000}/api/reviews" \
              -H "Content-Type: application/json" \
              -H "X-Signature-256: sha256=$SIG" --data-binary "$BODY"
          '''
        }
      }
    }
  }
}
