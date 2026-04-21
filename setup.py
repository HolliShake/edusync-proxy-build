import os
import subprocess
import shutil
from dotenv import load_dotenv


ABSPATH = os.path.abspath(os.path.dirname(__file__))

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
    # 1. Load setup script secrets (cloning/pulling variables)
    env_path = os.path.join(ABSPATH, '.env')
    load_dotenv(env_path)
    
    # 2. Load application runtime variables (PORT, NEXTAUTH, etc)
    env_next_path = os.path.join(ABSPATH, '.env.next')
    if os.path.isfile(env_next_path):
        load_dotenv(env_next_path, override=True)

    github_repo = os.getenv('PY_GITHUB_REPO')
    pat = os.getenv('PY_PERSONAL_ACCESSTOKEN')
    branch = os.getenv('PY_BRANCH')
    build_env = os.getenv('ENV')

    if not github_repo or not pat:
        print("Error: PY_GITHUB_REPO or PY_PERSONAL_ACCESSTOKEN is missing in the .env file.")
        return

    # --- ENVIRONMENT SETUP ---
    custom_env = os.environ.copy()
    custom_env['NODE_OPTIONS'] = '--max_old_space_size=8192'
    custom_env['RAYON_NUM_THREADS'] = '4'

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

    repo_dir = os.path.join(ABSPATH, repo_name)

    # --- 1. CLONE OR PULL REPOSITORY ---
    auth_url = f"https://{pat}@{repo_path}"
    if os.path.isdir(repo_dir):
        print(f"--- Directory '{repo_name}' already exists. Updating. ---\n")
        
        # Ensure we fetch and checkout the correct branch before pulling
        stream_command(['git', 'fetch', '--all'], cwd=repo_dir, env_vars=custom_env)
        
        if branch:
            print(f"--- Checking out branch '{branch}' ---\n")
            if stream_command(['git', 'checkout', branch], cwd=repo_dir, env_vars=custom_env) != 0:
                print(f"\nError: Failed to checkout branch {branch}.")
                return
            
            print(f"--- Pulling latest updates for '{branch}' ---\n")
            git_command = ['git', 'pull', auth_url, branch]
        else:
            print("--- Pulling latest updates for default branch ---\n")
            git_command = ['git', 'pull', auth_url]
            
        if stream_command(git_command, cwd=repo_dir, env_vars=custom_env) != 0:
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
        
        if stream_command(git_command, cwd=ABSPATH, env_vars=custom_env) != 0:
            print("\nError: Failed to clone the repository.")
            return
        print("\nRepository cloned successfully!\n")

    # --- 2. NEXT.JS ENV FILE SETUP ---
    if build_env:
        source_env_file = os.path.join(repo_dir, f".env.{build_env}")
        target_env_file = os.path.join(repo_dir, ".env")

        if os.path.isfile(source_env_file):
            shutil.copy(source_env_file, target_env_file)
            print(f"--- Copied {source_env_file} to {target_env_file} ---\n")

    # --- 3 & 4. NPM INSTALL & BUILD ---
    # NPM INSTALL
    print(f"--- Starting npm install in directory: {repo_name} ---\n")
    if stream_command(['npm', 'install'], cwd=repo_dir, use_shell=True, env_vars=custom_env) != 0:
        print("\nError: npm install failed.")
        return
    print("\nDependencies installed successfully!\n")

    # NPM RUN BUILD
    print(f"--- Starting npm run build in directory: {repo_name} ---\n")
    if stream_command(['npm', 'run', 'prod-build'], cwd=repo_dir, use_shell=True, env_vars=custom_env) != 0:
        print("\nError: npm run build failed.")
        return
    print("\nNext.js application built successfully!\n")

    # --- 5. COPY STANDALONE BUILD TO ./dist/EdusyncUI ---
    dist_dir = os.path.join(ABSPATH, "dist")
    target_app_path = os.path.join(dist_dir, "EdusyncUI")
    
    # Next.js standalone outputs the actual runnable app inside a subdirectory named after the app/repo.
    # We want to copy everything inside `edusync/.next/standalone/edusync` directly to `dist/EdusyncUI`
    standalone_dir = os.path.join(repo_dir, ".next", "standalone", repo_name)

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
        print("Copied: .next/standalone/repo_name")
    else:
        print("Error: Failed to copy standalone build.")
        return

    # Copy static assets into .next/static (not included in standalone output)
    static_src = os.path.join(repo_dir, ".next", "static")
    
    # Since we copied the inner `standalone/repo_name` directly into `target_app_path`,
    # the server.js is right inside `target_app_path`.
    standalone_server_dir = target_app_path
        
    static_dest = os.path.join(standalone_server_dir, ".next", "static")
    if os.path.isdir(static_src):
        if robocopy_dir(static_src, static_dest):
            print("Copied: .next/static")

    # Copy public folder
    public_src = os.path.join(repo_dir, "public")
    public_dest = os.path.join(standalone_server_dir, "public")
    if os.path.isdir(public_src):
        if robocopy_dir(public_src, public_dest):
            print("Copied: public")

    # Copy .env.next to the app's .env file
    env_dest = os.path.join(standalone_server_dir, ".env")
    env_next_path = os.path.join(ABSPATH, '.env.next')
    if os.path.isfile(env_next_path):
        shutil.copy2(env_next_path, env_dest)
        print("Copied: .env.next -> .env in target directory")
    else:
        env_src = os.path.join(repo_dir, ".env")
        if os.path.isfile(env_src):
            shutil.copy2(env_src, env_dest)
            print("Copied: repo .env -> .env in target directory")

    print("\nStandalone build files copied successfully!\n")

    # --- 6. GENERATE ecosystem.config.js WITH RUNTIME ENV VARS ---
    # Read the app's .env.next or .env from the dist folder
    runtime_env = {}
    if os.path.isfile(env_dest):
        with open(env_dest, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, _, v = line.partition('=')
                    runtime_env[k.strip()] = v.strip()

    # Override / inject critical runtime vars
    runtime_env['NODE_ENV'] = 'production'
    # Ensure trust host is there for NextAuth
    if 'AUTH_TRUST_HOST' not in runtime_env:
        runtime_env['AUTH_TRUST_HOST'] = 'true'
    if 'NEXTAUTH_TRUST_HOST' not in runtime_env:
        runtime_env['NEXTAUTH_TRUST_HOST'] = 'true'

    # Build the ecosystem.config.js env block
    env_block_lines = []
    for k, v in runtime_env.items():
        # Escape single quotes in values
        safe_v = str(v).replace("'", "\\'")
        env_block_lines.append(f"        '{k}': '{safe_v}'")

    env_block = ',\n'.join(env_block_lines)

    # Determine exactly where server.js will be running
    server_js_path = os.path.join(standalone_server_dir, "server.js").replace('\\', '/')

    ecosystem_content = f"""module.exports = {{
  apps: [
    {{
      name: "edusync-ui",
      script: "{server_js_path}",
      env: {{
{env_block}
      }},
    }}
  ]
}};
"""
    ecosystem_path = os.path.join(ABSPATH, "ecosystem.config.js")
    with open(ecosystem_path, 'w', encoding='utf-8') as f:
        f.write(ecosystem_content)
    print("Generated: ecosystem.config.js with runtime environment variables\n")

    # --- 7. START PM2 ---
    print(f"--- Starting PM2 Process via ecosystem.config.js ---\n")

    subprocess.run(['pm2', 'delete', 'edusync-ui'], shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    ecosystem_path = os.path.join(ABSPATH, "ecosystem.config.js")

    port_to_display = runtime_env.get('PORT', '3001')
    print(f"--- Binding server to port: {port_to_display} ---\n")
    pm2_command = ['pm2', 'start', ecosystem_path]

    if stream_command(pm2_command, use_shell=True, env_vars=custom_env) != 0:
        print("\nError: Failed to start PM2.")
        return

    print("\nPM2 started successfully! The Next.js application is now running.")

if __name__ == "__main__":
    clone_and_build_repository()