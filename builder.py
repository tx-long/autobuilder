import json
import yaml
import git
import os
import shutil
import subprocess
import glob
import logging
import time
import re
import paramiko

def _run_command(cmd, shell = True, cwd = None, check = True, timeout = None, env = None):
    subprocess.run(cmd, shell=shell, cwd=cwd, check=check, timeout=timeout, env=env)

def get_tags(github, url):
    tags = []
    app_ref = github.ls_remote(url)
    for line in app_ref.split('\n'):
        if not line:
            continue
        _, ref_name = line.split('\t')
        if ref_name.startswith('refs/tags/') and not ref_name.endswith('^{}'):
            tags.append(ref_name.split('/')[-1])
    return tags

def get_latest_tag(tags, type = "develop"):
    filter_tags = []
    for tag in tags:
        if type == "main" and len(tag.split(".")) == 3:
            filter_tags.append(tag)
        if type == "develop" and len(tag.split(".")) == 4:
            filter_tags.append(tag)

    filter_tags.sort(key=lambda x: tuple(map(int, x.split('.'))))
    return filter_tags[-1] if len(filter_tags) > 0 else None

def compare_versions(version1, version2):
    #return True if version1 is greater than version2
    version1_parts = version1.split(".")
    version2_parts = version2.split(".")
    for i in range(len(version1_parts)):
        if int(version1_parts[i]) > int(version2_parts[i]):
            return True
        elif int(version1_parts[i]) < int(version2_parts[i]):
            return False
    return False

def get_src_code(authenticated_url, latest_tag, build_folder):
    logging.info(f"Cloning from git...")
    repo = git.Repo.clone_from(authenticated_url, build_folder)
    logging.info(f"Checking out tag {latest_tag}...")
    repo.git.checkout(latest_tag)

def move_apk_file(app_name, latest_tag, config, curr_app_folder):
    apk_folder = config["config"]["apk_folder"]
    output_folder = os.path.join(curr_app_folder, config["config"]["output_folder"])
    os.makedirs(apk_folder, exist_ok=True)
    apk_files = glob.glob(os.path.join(output_folder, "*.apk"))
    if not apk_files:
        logging.warning("Warning: No .apk file found in buildfolder!")

    for apk_file in apk_files:
        dest_filename = f"{app_name}.{latest_tag}.apk"
        dest_path = os.path.join(apk_folder, dest_filename)
        logging.info(f"Found APK: {apk_file}. Copying to {dest_path}...")
        shutil.copy2(apk_file, dest_path)
        
        # Upload to remote server if configured
        auto_update_server = config["config"].get("auto_update_server")
        auto_update_password = config["config"].get("auto_update_password")
        if auto_update_server:
            remote_filename = f"{app_name}.{latest_tag}.apk"
            match = re.match(r"([^@]+)@([^:]+):(.+)", auto_update_server)
            username, host, base_remote_path = match.groups()
            remote_dir = f"{base_remote_path.rstrip('/')}/{app_name}"
                    
            logging.info(f"Uploading APK to {host}:{remote_dir} via SFTP with password...")
            try:
                ssh = paramiko.SSHClient()
                ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                ssh.connect(host, username=username, password=auto_update_password)
                sftp = ssh.open_sftp()
                
                # Ensure remote directory exists
                try:
                    sftp.stat(remote_dir)
                except IOError:
                    logging.info(f"Directory {remote_dir} does not exist.")
                remote_dir += f"/{remote_filename}" if len(latest_tag.split('.')) == 3 else f"/develop/{remote_filename}"
                logging.info("dest_path, remote_dir, %s, %s", dest_path, remote_dir)
                sftp.put(dest_path, remote_dir)
                sftp.close()
                ssh.close()
                logging.info("SFTP upload completed successfully.")
            except Exception as e:
                logging.error(f"Failed to upload via SFTP: {e}")
                raise   
                
        else:
            logging.error("Failed to parse auto_update_server format. Expected username@host:path")

def create_local_properties(config, build_folder):
    local_properties = f"sdk.dir={config['config']['android_sdk_path']}"
    with open(os.path.join(build_folder, "android", "local.properties"), "w") as f:
        f.write(local_properties)

def clean_android_folder(build_folder):
    # Grant execute permissions to the local wrapper
    _run_command("chmod +x android/gradlew", cwd=build_folder)

    expo_cache = os.path.join(build_folder, ".expo")
    if os.path.exists(expo_cache):
        try:
            logging.info("Purging corrupted Expo cache folder (.expo)...")
            shutil.rmtree(expo_cache)
        except Exception as e:
            logging.warning(f"Could not purge .expo cache: {e}")

    android_folder = os.path.join(build_folder, "android")
    try:
        logging.info("Running local gradlew clean...")
        _run_command("./gradlew clean", cwd=android_folder)
    except Exception as e:
        logging.warning(f"Gradlew clean optional step skipped or timed out: {e}. Proceeding anyway since directory is fresh.")


def config_and_build_apk(app_name, latest_tag, config, curr_app_folder):
    try:
        # Create target environment definitions
        create_local_properties(config, curr_app_folder)
        
        clean_android_folder(curr_app_folder)
        
        logging.info("Running npm install...")
        _run_command("npm install", cwd=curr_app_folder)

        logging.info("Running build apk file...")
        curr_app_android_path = os.path.join(curr_app_folder, "android")
        _run_command("./gradlew assembleRelease", cwd=curr_app_android_path)
        
        move_apk_file(app_name, latest_tag, config, curr_app_folder)
        
        logging.info(f"--- Build completed for {app_name} ---")
    except Exception as e:
        logging.warning(f"Error in config/build or move : {e}")
        raise

def build_app(app_name, authenticated_url, latest_tag, config):
    try:
        build_folder = config["config"]["build_folder"]
        logging.info(f"--- Starting build for {app_name} at tag {latest_tag} ---")

        curr_app_folder = os.path.join(build_folder, app_name)

        if os.path.exists(curr_app_folder):
            # git checkout to latest tag
            repo = git.Repo(curr_app_folder)
            repo.git.fetch()
            repo.git.checkout(latest_tag)
        else:
            # create folder
            os.makedirs(curr_app_folder)
            # Pull the target code framework
            get_src_code(authenticated_url, latest_tag, curr_app_folder)
            
        config_and_build_apk(app_name, latest_tag, config, curr_app_folder)

    except Exception as e:
        logging.warning(f"Error in build_app : {e}")
        raise

def auto_build_process():
    #load version.json
    with open("version.json", "r") as f:
        version_data = json.load(f)

    #read yml 
    with open("builder.yml", "r") as f:
        config = yaml.safe_load(f)
    git_ip = config["config"]["git_ip"]
    git_pta = config["config"]["git_PTA"]

    github = git.Git()
    for app in config["config"]["apps"]:
        try:
            logging.info(f"Processing app {app['name']}...")
            authenticated_url = f"http://oauth2:{git_pta}@{git_ip}/{app['path']}"
            tags = get_tags(github, authenticated_url)
            latest_develop_tag = get_latest_tag(tags, type="develop")
            latest_main_tag = get_latest_tag(tags, type="main")
            logging.info(f"Latest tag for {app['name']}: {latest_develop_tag}, main latest tag: {latest_main_tag}")
            logging.info(f"Version data for {app['name']}: {version_data[app['name']]}")
            if latest_develop_tag:
                if compare_versions(latest_develop_tag, version_data[app['name']]["develop"]):
                    build_app(app['name'], authenticated_url, latest_develop_tag, config)
                    version_data[app['name']]["develop"] = latest_develop_tag
            if latest_main_tag:
                if compare_versions(latest_main_tag, version_data[app['name']]["main"]):
                    build_app(app['name'], authenticated_url, latest_main_tag, config)
                    version_data[app['name']]["main"] = latest_main_tag
                    
        except Exception as e:
            logging.error(f"Processing failed for {app['name']}: {e}")
            continue

    #write version.json
    with open("version.json", "w") as f:
        json.dump(version_data, f, indent=4)

if __name__ == "__main__":
    #setting up log file
    logging.basicConfig(
        filename="builder.log", 
        filemode='w',
        format='%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        level=logging.INFO
    )
    logging.info("Starting auto build process...")
    while True:
        auto_build_process()
        time.sleep(600)
    logging.info("The auto build process is ended!")
    