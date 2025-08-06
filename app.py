from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
import os
from datetime import datetime
from flask import jsonify


app = Flask(__name__)
app.secret_key = 'your_secret_key_here'

# Configuration
UPLOAD_FOLDER = 'static/profile_pics'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Ensure upload folder exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def init_db():
    conn = sqlite3.connect('sharetube.db')
    cursor = conn.cursor()
    
    # Create users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            age INTEGER NOT NULL,
            gender TEXT NOT NULL,
            profile_pic TEXT,
            is_creator BOOLEAN DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Create videos table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            caption TEXT NOT NULL,
            video_path TEXT NOT NULL,
            thumbnail_path TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Create followers table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS followers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creator_id INTEGER NOT NULL,
            follower_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (creator_id) REFERENCES users (id),
            FOREIGN KEY (follower_id) REFERENCES users (id),
            UNIQUE (creator_id, follower_id)
        )
    ''')
    
    # Create likes table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            video_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (video_id) REFERENCES videos (id),
            UNIQUE (user_id, video_id)
        )
    ''')
    
    # Create comments table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            video_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (video_id) REFERENCES videos (id)
        )
    ''')
    
    conn.commit()
    conn.close()

init_db()

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        age = request.form['age']
        gender = request.form['gender']
        profile_pic = request.files['profile_pic']
        
        # Validate password match
        if password != confirm_password:
            flash('Passwords do not match', 'error')
            return redirect(url_for('register'))
        
        # Check if email already exists
        conn = sqlite3.connect('sharetube.db')
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM users WHERE email = ?', (email,))
        if cursor.fetchone() is not None:
            flash('Email already registered', 'error')
            conn.close()
            return redirect(url_for('register'))
        
        # Handle profile picture upload
        filename = None
        if profile_pic and allowed_file(profile_pic.filename):
            filename = secure_filename(profile_pic.filename)
            profile_pic.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
        # Hash password
        hashed_password = generate_password_hash(password)
        
        # Insert new user
        cursor.execute('''
            INSERT INTO users (email, password, age, gender, profile_pic)
            VALUES (?, ?, ?, ?, ?)
        ''', (email, hashed_password, age, gender, filename))
        
        conn.commit()
        conn.close()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        conn = sqlite3.connect('sharetube.db')
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE email = ?', (email,))
        user = cursor.fetchone()
        conn.close()
        
        if user and check_password_hash(user[2], password):
            session['user_id'] = user[0]
            session['user_email'] = user[1]
            session['user_profile_pic'] = user[5]
            return redirect(url_for('feed'))
        else:
            return render_template('login.html', error='Invalid email or password')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    conn = sqlite3.connect('sharetube.db')
    cursor = conn.cursor()
    
    # Get user data
    cursor.execute('SELECT email, profile_pic, is_creator FROM users WHERE id = ?', (user_id,))
    user_data = cursor.fetchone()
    
    if not user_data:
        conn.close()
        flash('User not found', 'error')
        return redirect(url_for('login'))
    
    email, profile_pic, is_creator = user_data
    
    # Handle become creator request
    if request.method == 'POST' and 'become_creator' in request.form:
        cursor.execute('UPDATE users SET is_creator = 1 WHERE id = ?', (user_id,))
        conn.commit()
        is_creator = True
        flash('You are now a creator! You can upload videos.', 'success')
    
    # Handle video upload
    if request.method == 'POST' and 'upload_video' in request.form and is_creator:
        caption = request.form['caption']
        video = request.files['video']
        
        if not video or not allowed_file(video.filename):
            flash('Please select a valid video file', 'error')
        elif not caption:
            flash('Please enter a caption', 'error')
        else:
            # Save video
            video_filename = secure_filename(f"{user_id}_{datetime.now().timestamp()}.{video.filename.rsplit('.', 1)[1].lower()}")
            video_path = os.path.join('static/videos', video_filename)
            os.makedirs(os.path.dirname(video_path), exist_ok=True)
            video.save(video_path)
            
            # Save to database
            cursor.execute('''
                INSERT INTO videos (user_id, caption, video_path)
                VALUES (?, ?, ?)
            ''', (user_id, caption, video_filename))
            conn.commit()
            flash('Video uploaded successfully!', 'success')
    
    # Get user's videos
    cursor.execute('''
        SELECT id, caption, video_path, created_at 
        FROM videos 
        WHERE user_id = ? 
        ORDER BY created_at DESC
    ''', (user_id,))
    videos = cursor.fetchall()
    
    conn.close()
    
    # Prepare user data for template
    current_user = {
        'email': email,
        'profile_pic': profile_pic
    }
    
    return render_template('upload.html', 
                         is_creator=is_creator, 
                         videos=videos,
                         current_user=current_user)

# Update the allowed_file function to include video extensions
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in {'png', 'jpg', 'jpeg', 'gif', 'mp4', 'mov', 'avi'}

@app.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    profile_user_id = request.args.get('user_id', user_id, type=int)
    is_own_profile = (user_id == profile_user_id)
    
    conn = sqlite3.connect('sharetube.db')
    cursor = conn.cursor()
    
    # Get profile user data
    cursor.execute('''
        SELECT id, email, profile_pic, is_creator,
               (SELECT COUNT(*) FROM followers WHERE creator_id = ?) as follower_count
        FROM users 
        WHERE id = ?
    ''', (profile_user_id, profile_user_id))
    profile_user = cursor.fetchone()
    
    if not profile_user:
        conn.close()
        flash('User not found', 'error')
        return redirect(url_for('feed'))
    
    # Check if current user follows this profile user
    cursor.execute('''
        SELECT 1 FROM followers 
        WHERE creator_id = ? AND follower_id = ?
    ''', (profile_user_id, user_id))
    is_following = cursor.fetchone() is not None
    
    # Get total likes for all user's videos
    cursor.execute('''
        SELECT COUNT(*) FROM likes l
        JOIN videos v ON l.video_id = v.id
        WHERE v.user_id = ?
    ''', (profile_user_id,))
    total_likes = cursor.fetchone()[0]
    
    # Get user's videos with like counts
    cursor.execute('''
        SELECT v.id, v.caption, v.video_path, v.created_at,
               (SELECT COUNT(*) FROM likes l WHERE l.video_id = v.id) as like_count
        FROM videos v
        WHERE v.user_id = ?
        ORDER BY v.created_at DESC
    ''', (profile_user_id,))
    videos = cursor.fetchall()
    
    conn.close()
    
    current_user = {
        'id': profile_user[0],
        'email': profile_user[1],
        'profile_pic': profile_user[2],
        'is_creator': profile_user[3]
    }
    
    videos = [{
        'id': v[0],
        'caption': v[1],
        'video_path': v[2],
        'created_at': v[3],
        'like_count': v[4]
    } for v in videos]
    
    return render_template('profile.html',
                         current_user=current_user,
                         videos=videos,
                         total_likes=total_likes,
                         total_followers=profile_user[4],
                         is_own_profile=is_own_profile,
                         is_following=is_following)


@app.route('/feed')
def feed():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    conn = sqlite3.connect('sharetube.db')
    cursor = conn.cursor()
    
    # Get user data
    cursor.execute('SELECT email, profile_pic FROM users WHERE id = ?', (user_id,))
    user_data = cursor.fetchone()
    
    if not user_data:
        conn.close()
        flash('User not found', 'error')
        return redirect(url_for('login'))
    
    email, profile_pic = user_data
    
    # Get all videos with like and comment counts (for "For You" feed)
    cursor.execute('''
        SELECT v.id, v.caption, v.video_path, v.created_at, 
               u.id as user_id, u.email, u.profile_pic,
               (SELECT COUNT(*) FROM likes l WHERE l.video_id = v.id) as like_count,
               (SELECT COUNT(*) FROM comments c WHERE c.video_id = v.id) as comment_count,
               EXISTS(SELECT 1 FROM likes l WHERE l.video_id = v.id AND l.user_id = ?) as user_has_liked
        FROM videos v
        JOIN users u ON v.user_id = u.id
        ORDER BY v.created_at DESC
    ''', (user_id,))
    all_videos = cursor.fetchall()
    
    # Get following videos with like and comment counts (for "Following" feed)
    cursor.execute('''
        SELECT v.id, v.caption, v.video_path, v.created_at, 
               u.id as user_id, u.email, u.profile_pic,
               (SELECT COUNT(*) FROM likes l WHERE l.video_id = v.id) as like_count,
               (SELECT COUNT(*) FROM comments c WHERE c.video_id = v.id) as comment_count,
               EXISTS(SELECT 1 FROM likes l WHERE l.video_id = v.id AND l.user_id = ?) as user_has_liked
        FROM videos v
        JOIN users u ON v.user_id = u.id
        JOIN followers f ON v.user_id = f.creator_id
        WHERE f.follower_id = ?
        ORDER BY v.created_at DESC
    ''', (user_id, user_id))
    following_videos = cursor.fetchall()
    
    # Get comments for all videos
    cursor.execute('''
        SELECT c.video_id, c.text, c.created_at,
               u.id as user_id, u.email, u.profile_pic
        FROM comments c
        JOIN users u ON c.user_id = u.id
        ORDER BY c.created_at DESC
    ''')
    all_comments = cursor.fetchall()
    
    conn.close()
    
    # Convert to list of dictionaries for easier template handling
    def create_video_dict(video):
        video_id = video[0]
        comments = [c for c in all_comments if c[0] == video_id]
        
        return {
            'id': video_id,
            'caption': video[1],
            'video_path': video[2],
            'created_at': video[3],
            'user': {
                'id': video[4],
                'email': video[5],
                'profile_pic': video[6]
            },
            'likes': {
                'count': video[7],
                'user_has_liked': bool(video[9])  # Convert 1/0 to True/False
            },
            'comments': [{
                'text': c[1],
                'created_at': c[2],
                'user': {
                    'id': c[3],
                    'email': c[4],
                    'profile_pic': c[5]
                }
            } for c in comments]
        }
    
    all_videos = [create_video_dict(v) for v in all_videos]
    following_videos = [create_video_dict(v) for v in following_videos]
    
    current_user = {
        'email': email,
        'profile_pic': profile_pic
    }
    
    return render_template('feed.html', 
                         current_user=current_user,
                         all_videos=all_videos,
                         following_videos=following_videos)

@app.route('/like_video', methods=['POST'])
def like_video():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'})
    
    user_id = session['user_id']
    data = request.get_json()
    video_id = data.get('video_id')
    
    conn = sqlite3.connect('sharetube.db')
    cursor = conn.cursor()
    
    try:
        # Check if user already liked the video
        cursor.execute('SELECT id FROM likes WHERE user_id = ? AND video_id = ?', (user_id, video_id))
        existing_like = cursor.fetchone()
        
        if existing_like:
            # Unlike the video
            cursor.execute('DELETE FROM likes WHERE id = ?', (existing_like[0],))
            action = 'unliked'
        else:
            # Like the video
            cursor.execute('INSERT INTO likes (user_id, video_id) VALUES (?, ?)', (user_id, video_id))
            action = 'liked'
        
        conn.commit()
        
        # Get updated like count
        cursor.execute('SELECT COUNT(*) FROM likes WHERE video_id = ?', (video_id,))
        like_count = cursor.fetchone()[0]
        
        conn.close()
        
        return jsonify({
            'success': True,
            'action': action,
            'like_count': like_count
        })
    except Exception as e:
        conn.close()
        return jsonify({
            'success': False,
            'error': str(e)
        })

@app.route('/add_comment', methods=['POST'])
def add_comment():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'})
    
    user_id = session['user_id']
    data = request.get_json()
    video_id = data.get('video_id')
    text = data.get('text').strip()
    
    if not text:
        return jsonify({'success': False, 'error': 'Comment cannot be empty'})
    
    conn = sqlite3.connect('sharetube.db')
    cursor = conn.cursor()
    
    try:
        # Add the comment
        cursor.execute('''
            INSERT INTO comments (user_id, video_id, text)
            VALUES (?, ?, ?)
        ''', (user_id, video_id, text))
        
        # Get the new comment with user info
        cursor.execute('''
            SELECT c.id, c.text, c.created_at,
                   u.id, u.email, u.profile_pic
            FROM comments c
            JOIN users u ON c.user_id = u.id
            WHERE c.id = last_insert_rowid()
        ''')
        comment_data = cursor.fetchone()
        
        conn.commit()
        conn.close()
        
        if comment_data:
            comment = {
                'id': comment_data[0],
                'text': comment_data[1],
                'created_at': comment_data[2],
                'user': {
                    'id': comment_data[3],
                    'email': comment_data[4],
                    'profile_pic': comment_data[5]
                }
            }
            
            return jsonify({
                'success': True,
                'comment': comment
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Failed to retrieve comment'
            })
    except Exception as e:
        conn.close()
        return jsonify({
            'success': False,
            'error': str(e)
        })
@app.route('/toggle_follow', methods=['POST'])
def toggle_follow():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'})
    
    user_id = session['user_id']
    data = request.get_json()
    creator_id = data.get('creator_id')
    action = data.get('action')
    
    if not creator_id or action not in ['follow', 'unfollow']:
        return jsonify({'success': False, 'error': 'Invalid request'})
    
    conn = sqlite3.connect('sharetube.db')
    cursor = conn.cursor()
    
    try:
        if action == 'follow':
            # Follow the creator
            cursor.execute('''
                INSERT OR IGNORE INTO followers (creator_id, follower_id)
                VALUES (?, ?)
            ''', (creator_id, user_id))
            action_result = 'followed'
        else:
            # Unfollow the creator
            cursor.execute('''
                DELETE FROM followers 
                WHERE creator_id = ? AND follower_id = ?
            ''', (creator_id, user_id))
            action_result = 'unfollowed'
        
        conn.commit()
        
        # Get updated follower count
        cursor.execute('SELECT COUNT(*) FROM followers WHERE creator_id = ?', (creator_id,))
        follower_count = cursor.fetchone()[0]
        
        conn.close()
        
        return jsonify({
            'success': True,
            'action': action_result,
            'follower_count': follower_count
        })
    except Exception as e:
        conn.close()
        return jsonify({
            'success': False,
            'error': str(e)
        })

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
