import React, { useState, useEffect } from 'react';
import './App.css';

function App() {
  const [currentScreen, setCurrentScreen] = useState('user');
  const [message, setMessage] = useState('');
  const [properties, setProperties] = useState([]);
  const [selectedPropertyId, setSelectedPropertyId] = useState(null);

  // Load properties on component mount
  useEffect(() => {
    loadProperties();
  }, []);

  const loadProperties = async () => {
    try {
      const response = await fetch('http://localhost:8001/api/properties');
      const data = await response.json();
      setProperties(data.properties || []);
    } catch (error) {
      console.error('Error loading properties:', error);
    }
  };

  const handleMessageSubmit = async (e) => {
    e.preventDefault();
    if (!message.trim()) return;

    try {
      const response = await fetch('http://localhost:8001/api/message', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          content: message,
          selected_property_id: selectedPropertyId
        }),
      });
      const data = await response.json();
      alert(data.response);
      setMessage('');
    } catch (error) {
      console.error('Error:', error);
    }
  };

  const handleFileUpload = async (e) => {
    const selectedFile = e.target.files[0];
    if (!selectedFile) return;

    const formData = new FormData();
    formData.append('file', selectedFile);

    try {
      const response = await fetch('http://localhost:8001/api/upload', {
        method: 'POST',
        body: formData,
      });
      const data = await response.json();

      // Add new property to the list
      const newProperty = {
        id: data.property_id || Date.now(),
        filename: data.filename,
        property_name: data.property_name || data.filename,
        uploadedAt: new Date().toLocaleString()
      };
      setProperties(prev => [...prev, newProperty]);

      alert(data.message);
      e.target.value = '';
    } catch (error) {
      console.error('Error:', error);
    }
  };

  const AdminScreen = () => (
    <>
      <main className="App-main admin-main">
        <div className="admin-content">
          <h2>物件管理</h2>
          <div className="upload-section">
            <input
              type="file"
              onChange={handleFileUpload}
              className="file-input"
              id="admin-file-upload"
              accept=".txt,.pdf,.doc,.docx"
            />
            <label htmlFor="admin-file-upload" className="upload-button">
              物件ファイルをアップロード
            </label>
          </div>

          <div className="properties-list">
            <h3>管理物件一覧 ({properties.length}件)</h3>
            {properties.length === 0 ? (
              <p className="no-properties">まだ物件が登録されていません</p>
            ) : (
              <div className="property-cards">
                {properties.map(property => (
                  <div key={property.id} className="property-card">
                    <h4>{property.property_name || property.filename}</h4>
                    <p className="property-filename">ファイル名: {property.filename}</p>
                    <p className="property-date">アップロード: {property.uploadedAt}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </main>
    </>
  );

  const UserScreen = () => (
    <>
      <main className="App-main user-main">
        <div className="user-content">
          <h2>物件検索・相談</h2>
          <p>登録物件数: {properties.length}件</p>

          {properties.length > 0 && (
            <div className="property-selector">
              <h3>検索対象物件を選択</h3>
              <div className="property-select-list">
                <div
                  className={`property-select-item ${selectedPropertyId === null ? 'selected' : ''}`}
                  onClick={() => setSelectedPropertyId(null)}
                >
                  すべての物件
                </div>
                {properties.map(property => (
                  <div
                    key={property.id}
                    className={`property-select-item ${selectedPropertyId === property.id ? 'selected' : ''}`}
                    onClick={() => setSelectedPropertyId(property.id)}
                  >
                    {property.property_name || property.filename}
                  </div>
                ))}
              </div>
            </div>
          )}

          {properties.length === 0 && (
            <p className="no-properties">現在、検索可能な物件がありません</p>
          )}
        </div>
      </main>

      <footer className="App-footer">
        <div className="chat-interface">
          <form onSubmit={handleMessageSubmit} className="message-form">
            <div className="file-upload">
              <input
                type="file"
                onChange={handleFileUpload}
                className="file-input"
                id="user-file-upload"
              />
              <label htmlFor="user-file-upload" className="file-button">
                +
              </label>
            </div>
            <input
              type="text"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder={
                selectedPropertyId
                  ? `${properties.find(p => p.id === selectedPropertyId)?.property_name || '選択物件'}について質問してください...`
                  : "物件について質問してください..."
              }
              className="message-input"
            />
            <button type="submit" className="send-button">送信</button>
          </form>
        </div>
      </footer>
    </>
  );

  return (
    <div className="App">
      <header className="App-header">
        <h1>SumaiAgent</h1>
        <nav className="header-nav">
          <button
            className={`nav-button ${currentScreen === 'admin' ? 'active' : ''}`}
            onClick={() => setCurrentScreen('admin')}
          >
            管理者用
          </button>
          <button
            className={`nav-button ${currentScreen === 'user' ? 'active' : ''}`}
            onClick={() => setCurrentScreen('user')}
          >
            ユーザー用
          </button>
        </nav>
      </header>

      {currentScreen === 'admin' ? <AdminScreen /> : <UserScreen />}
    </div>
  );
}

export default App;