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
        [key: 'BRANCH', value: '$.pull_request.head.ref'],
        [key: 'BASE', value: '$.pull_request.base.ref'],
        [key: 'MERGED', value: '$.pull_request.merged'],
        [key: 'MERGE_SHA', value: '$.pull_request.merge_commit_sha']
      ],
      tokenCredentialId: 'webhook-token',
      regexpFilterText: '$ACTION:$MERGED',
      regexpFilterExpression: '^((opened|synchronize|reopened):.*|closed:true)$'
    )
  }
  stages {
    stage('Request review') {
      when { expression { return env.PR?.trim() && env.ACTION != 'closed' } }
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
    stage('Request deployment') {
      when { expression { return env.ACTION == 'closed' } }  // only merged PRs reach here
      steps {
        withCredentials([string(credentialsId: 'api-secret', variable: 'SECRET')]) {
          sh '''
            set +x
            BODY=$(jq -nc --arg r "$REPO" --argjson p "$PR" --arg h "$SHA" --arg m "$MERGE_SHA" --arg b "$BASE" \
              '{repo:$r, pr_number:$p, head_sha:$h, merge_sha:$m, branch:$b}')
            SIG=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$SECRET" | awk '{print $NF}')
            curl -sS --fail-with-body -X POST "${API_URL:-http://localhost:8000}/api/deployments" \
              -H "Content-Type: application/json" \
              -H "X-Signature-256: sha256=$SIG" --data-binary "$BODY"
          '''
        }
      }
    }
  }
}
