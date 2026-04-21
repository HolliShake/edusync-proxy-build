module.exports = {
  apps: [
    {
      name: "edusync-ui",
      script: "C:/Users/dtoDev/Desktop/edusync_test/dist/EdusyncUI/server.js",
      env: {
        'PORT': '3001',
        'NEXTAUTH_URL': 'http://localhost:3001',
        'NEXTAUTH_SECRET': '',
        'SESSION_SECRET': '',
        'NEXT_PUBLIC_GOOGLE_CLIENT_ID': '',
        'AUTH_GOOGLE_SECRET': '',
        'NEXT_PUBLIC_AZURE_TENANT_ID': '',
        'NEXT_PUBLIC_AZURE_CLIENT_ID': '',
        'AUTH_AZURE_CLIENT_SECRET': '',
        'BACKEND_API_URL': 'https://cqi.ustp.edu.ph/dev',
        'BACKEND_FILES_URL': 'https://cqi.ustp.edu.ph/files/',
        'MAP_KEY': '',
        'ACCESS_LIST_KEY': '',
        'ACCESS_LIST_IV': '',
        'NEXT_PUBLIC_EVERIFY_CLIENT_ID': 'your-client-id',
        'NEXT_PUBLIC_EVERIFY_CLIENT_SECRET': 'your-client-secret',
        'NEXT_PUBLIC_EVERIFY_ENV': 'sandbox   # or "production"',
        'ENABLE_ADMIN': 'true',
        'NODE_ENV': 'production',
        'AUTH_TRUST_HOST': 'true',
        'NEXTAUTH_TRUST_HOST': 'true'
      },
    }
  ]
};
