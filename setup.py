import os
import subprocess
import shutil
from dotenv import load_dotenv

def stream_command(command, cwd=None, use_shell=False, env_vars=None):
    """Helper function to run a command, stream its output, and return the exit code."""
    try:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',  
            errors='replace',  
            bufsize=1,
            shell=use_shell,
            env=env_vars       
        )

        for line in process.stdout:
            print(f"> {line}", end='')

        process.wait()
        return process.returncode
    except Exception as e:
        print(f"\nAn unexpected error occurred: {e}")
        return -1

def clone_and_build_repository():
    load_dotenv()

    github_repo = os.getenv('GITHUB_REPO')
    pat = os.getenv('PERSONAL_ACCESSTOKEN')
    branch = os.getenv('BRANCH')
    build_env = os.getenv('ENV')
    port = os.getenv('PORT', '3001')
    host = os.getenv('HOST', 'localhost')
    nextauth_secret = os.getenv('NEXTAUTH_SECRET')
    session_secret = os.getenv('SESSION_SECRET')

    # Auto-derive NEXTAUTH_URL from HOST+PORT if not explicitly set
    nextauth_url = os.getenv('NEXTAUTH_URL') or os.getenv('NEXT_AUTH_URL')
    if not nextauth_url:
        scheme = 'https' if not host.startswith('localhost') and not host.startswith('127.') else 'http'
        nextauth_url = f"{scheme}://{host}" if port not in ('80', '443') else f"{scheme}://{host}"
        print(f"--- NEXTAUTH_URL auto-derived: {nextauth_url} ---\n")

    if not github_repo or not pat:
        print("Error: GITHUB_REPO or PERSONAL_ACCESSTOKEN is missing in the .env file.")
        return

    # --- ENVIRONMENT SETUP ---
    custom_env = os.environ.copy()
    custom_env['NODE_OPTIONS'] = '--max_old_space_size=8192'
    custom_env['RAYON_NUM_THREADS'] = '4'
    custom_env['PORT'] = port

    if build_env:
        custom_env['ENV'] = build_env
        print(f"--- Build environment set to: {build_env} ---\n")

    # --- URL STANDARDIZATION ---
    if github_repo.startswith("https://"):
        repo_path = github_repo[8:]
    elif github_repo.startswith("http://"):
        repo_path = github_repo[7:]
    else:
        repo_path = github_repo

    repo_name = repo_path.split('/')[-1]
    if repo_name.endswith('.git'):
        repo_name = repo_name[:-4]

    # --- 1. CLONE OR PULL REPOSITORY ---
    auth_url = f"https://{pat}@{repo_path}"
    if os.path.isdir(repo_name):
        print(f"--- Directory '{repo_name}' already exists. Pulling latest updates. ---\n")
        git_command = ['git', 'pull', auth_url]
        if branch:
            git_command.append(branch)
            
        if stream_command(git_command, cwd=repo_name, env_vars=custom_env) != 0:
            print("\nError: Failed to pull the repository.")
            return
        print("\nRepository updated successfully!\n")
    else:
        git_command = ['git', 'clone']
        if branch:
            git_command.extend(['-b', branch])
            print(f"--- Starting clone for branch '{branch}' of: {github_repo} ---\n")
        else:
            print(f"--- Starting clone for default branch of: {github_repo} ---\n")
            
        git_command.extend(['--progress', auth_url])
        
        if stream_command(git_command, env_vars=custom_env) != 0:
            print("\nError: Failed to clone the repository.")
            return
        print("\nRepository cloned successfully!\n")

    # --- 2. NEXT.JS ENV FILE SETUP ---
    if build_env:
        source_env_file = os.path.join(repo_name, f".env.{build_env}")
        target_env_file = os.path.join(repo_name, ".env")

        if os.path.isfile(source_env_file):
            shutil.copy(source_env_file, target_env_file)
            print(f"--- Copied {source_env_file} to {target_env_file} ---\n")

    # --- 3 & 4. NPM INSTALL & BUILD ---
    # NPM INSTALL
    print(f"--- Starting npm install in directory: {repo_name} ---\n")
    if stream_command(['npm', 'install'], cwd=repo_name, use_shell=True, env_vars=custom_env) != 0:
        print("\nError: npm install failed.")
        return
    print("\nDependencies installed successfully!\n")

    # NPM RUN BUILD
    print(f"--- Starting npm run build in directory: {repo_name} ---\n")
    if stream_command(['npm', 'run', 'prod-build'], cwd=repo_name, use_shell=True, env_vars=custom_env) != 0:
        print("\nError: npm run build failed.")
        return
    print("\nNext.js application built successfully!\n")

    # --- 5. COPY STANDALONE BUILD TO ./dist/EdusyncUI ---
    dist_dir = os.path.join(".", "dist")
    target_app_path = os.path.join(dist_dir, "EdusyncUI")
    standalone_dir = os.path.join(repo_name, ".next", "standalone")

    if not os.path.isdir(standalone_dir):
        print(f"Error: Standalone build folder not found at '{standalone_dir}'.")
        print("Make sure 'output: \"standalone\"' is set in next.config.js.")
        return

    print(f"--- Copying standalone build to: {target_app_path} ---\n")

    # Delete the old target directory if it exists to ensure a clean copy
    if os.path.exists(target_app_path):
        # Use robocopy /MIR with empty dir to delete long paths, then rmdir
        empty_tmp = os.path.join(dist_dir, "_empty_tmp")
        os.makedirs(empty_tmp, exist_ok=True)
        subprocess.run(['robocopy', empty_tmp, target_app_path, '/MIR', '/NFL', '/NDL', '/NJH', '/NJS'],
                        shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(target_app_path, ignore_errors=True)
        shutil.rmtree(empty_tmp, ignore_errors=True)

    os.makedirs(target_app_path, exist_ok=True)

    def robocopy_dir(src, dest):
        """Use robocopy to copy directories, handling Windows long paths."""
        os.makedirs(dest, exist_ok=True)
        result = subprocess.run(
            ['robocopy', src, dest, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NC', '/NS', '/NP'],
            shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        # robocopy exit codes < 8 mean success
        return result.returncode < 8

    # Copy the standalone output (includes server.js, minimal node_modules, etc.)
    if robocopy_dir(standalone_dir, target_app_path):
        print("Copied: .next/standalone")
    else:
        print("Error: Failed to copy standalone build.")
        return

    # Copy static assets into .next/static (not included in standalone output)
    static_src = os.path.join(repo_name, ".next", "static")
    static_dest = os.path.join(target_app_path, ".next", "static")
    if os.path.isdir(static_src):
        if robocopy_dir(static_src, static_dest):
            print("Copied: .next/static")

    # Copy public folder
    public_src = os.path.join(repo_name, "public")
    public_dest = os.path.join(target_app_path, "public")
    if os.path.isdir(public_src):
        if robocopy_dir(public_src, public_dest):
            print("Copied: public")

    # Copy .env file
    env_src = os.path.join(repo_name, ".env")
    env_dest = os.path.join(target_app_path, ".env")
    if os.path.isfile(env_src):
        shutil.copy2(env_src, env_dest)
        print("Copied: .env")

    # Inject NEXTAUTH_URL into the copied .env
    env_keys_to_inject = {}
    if nextauth_url:
        env_keys_to_inject['NEXTAUTH_URL'] = nextauth_url
        # Also set internal URL so server-side NextAuth calls go directly to Node
        env_keys_to_inject['NEXTAUTH_URL_INTERNAL'] = f'http://localhost:{port}'
    if nextauth_secret:
        env_keys_to_inject['NEXTAUTH_SECRET'] = nextauth_secret
    if session_secret:
        env_keys_to_inject['SESSION_SECRET'] = session_secret
    # Always trust the host header since we're behind IIS ARR
    env_keys_to_inject['NEXTAUTH_TRUST_HOST'] = 'true'
    env_keys_to_inject['AUTH_TRUST_HOST'] = 'true'

    if env_keys_to_inject:
        env_file = env_dest if os.path.isfile(env_dest) else None
        if env_file:
            with open(env_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            # Remove existing keys that we're about to inject
            lines = [l for l in lines if not any(l.startswith(f'{k}=') for k in env_keys_to_inject)]
            for k, v in env_keys_to_inject.items():
                lines.append(f'{k}={v}\n')
                print(f"Injected: {k}={v}")
            with open(env_file, 'w', encoding='utf-8') as f:
                f.writelines(lines)
        else:
            with open(env_dest, 'w', encoding='utf-8') as f:
                for k, v in env_keys_to_inject.items():
                    f.write(f'{k}={v}\n')
                    print(f"Injected: {k}={v}")

    print("\nStandalone build files copied successfully!\n")

    # --- 6. GENERATE ecosystem.config.js WITH RUNTIME ENV VARS ---
    # Read the app's .env from the dist folder to get all baked-in vars
    runtime_env = {}
    if os.path.isfile(env_dest):
        with open(env_dest, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, _, v = line.partition('=')
                    runtime_env[k.strip()] = v.strip()

    # Inject variables from local .env.next if it exists
    env_next_path = os.path.join(".", ".env.next")
    if os.path.isfile(env_next_path):
        print(f"--- Fusing variables from {env_next_path} ---")
        with open(env_next_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, _, v = line.partition('=')
                    runtime_env[k.strip()] = v.strip()

    # Override / inject critical runtime vars
    runtime_env['NODE_ENV'] = 'production'
    runtime_env['PORT'] = port
    runtime_env['NEXTAUTH_URL'] = nextauth_url
    runtime_env['NEXTAUTH_TRUST_HOST'] = 'true'
    runtime_env['AUTH_TRUST_HOST'] = 'true'
    if nextauth_secret:
        runtime_env['NEXTAUTH_SECRET'] = nextauth_secret
    if session_secret:
        runtime_env['SESSION_SECRET'] = session_secret

    # Build the ecosystem.config.js env block
    env_block_lines = []
    for k, v in runtime_env.items():
        # Escape single quotes in values
        safe_v = str(v).replace("'", "\\'")
        env_block_lines.append(f"        '{k}': '{safe_v}'")

    env_block = ',\n'.join(env_block_lines)

    ecosystem_content = f"""module.exports = {{
  apps: [
    {{
      name: "edusync-ui",
      script: "./dist/EdusyncUI/server.js",
      env: {{
{env_block}
      }},
    }}
  ]
}};
"""
    ecosystem_path = os.path.join(".", "ecosystem.config.js")
    with open(ecosystem_path, 'w', encoding='utf-8') as f:
        f.write(ecosystem_content)
    print("Generated: ecosystem.config.js with runtime environment variables\n")

    # --- 7. START PM2 ---
    print(f"--- Starting PM2 Process via ecosystem.config.js ---\n")

    subprocess.run(['pm2', 'delete', 'edusync-ui'], shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print(f"--- Binding server to port: {port} ---\n")
    pm2_command = ['pm2', 'start', 'ecosystem.config.js']

    if stream_command(pm2_command, use_shell=True, env_vars=custom_env) != 0:
        print("\nError: Failed to start PM2.")
        return

    print("\nPM2 started successfully! The Next.js application is now running.")

if __name__ == "__main__":
    clone_and_build_repository()