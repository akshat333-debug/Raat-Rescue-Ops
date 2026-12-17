// Staff login against Cognito (USER_PASSWORD_AUTH over HTTPS). The ID token goes in sessionStorage,
// so closing the tab signs out; API Gateway checks it on every staff route.
const CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID
const URL_ = 'https://cognito-idp.ap-southeast-2.amazonaws.com/'

async function cognito(target, body) {
  const r = await fetch(URL_, {
    method: 'POST',
    headers: { 'content-type': 'application/x-amz-json-1.1', 'x-amz-target': `AWSCognitoIdentityProviderService.${target}` },
    body: JSON.stringify({ ClientId: CLIENT_ID, ...body }),
  })
  const data = await r.json()
  if (!r.ok) throw new Error(data.message || 'Sign-in failed')
  return data
}

function keep(result) {
  sessionStorage.setItem('idToken', result.AuthenticationResult.IdToken)
  return currentUser()
}

// returns the user, or { challenge } when Cognito wants a new password (first sign-in)
export async function signIn(username, password) {
  const r = await cognito('InitiateAuth', { AuthFlow: 'USER_PASSWORD_AUTH', AuthParameters: { USERNAME: username, PASSWORD: password } })
  if (r.ChallengeName === 'NEW_PASSWORD_REQUIRED') return { challenge: r.Session, username }
  return keep(r)
}

export async function setNewPassword(session, username, password) {
  return keep(await cognito('RespondToAuthChallenge', {
    ChallengeName: 'NEW_PASSWORD_REQUIRED', Session: session,
    ChallengeResponses: { USERNAME: username, NEW_PASSWORD: password },
  }))
}

export function signOut() {
  sessionStorage.removeItem('idToken')
}

export const token = () => sessionStorage.getItem('idToken')

export function currentUser() {
  const t = token()
  if (!t) return null
  const claims = JSON.parse(atob(t.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))
  if (claims.exp * 1000 < Date.now()) {
    signOut()
    return null
  }
  return { name: claims['cognito:username'], groups: claims['cognito:groups'] || [] }
}
